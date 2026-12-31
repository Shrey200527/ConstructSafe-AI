"""Idempotent, collision-safe sync of DB-referenced local files to Neon Object Storage.

Reads file references strictly from the Neon development database (read-only
transaction), validates local paths against traversal, computes SHA-256
checksums, checks for destination collisions before uploading, and optionally
verifies every object by downloading it to a temporary file and comparing its
SHA-256 against the local source.

Usage (from repo root):
    python backend/scripts/sync_local_files_to_neon.py --dry-run
    python backend/scripts/sync_local_files_to_neon.py --execute --verify
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from botocore.exceptions import ClientError
from sqlalchemy import select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings, get_settings  # noqa: E402
from app.db.models import ProcessingJob, Report, Video  # noqa: E402
from app.db.session import dispose_engine, get_engine  # noqa: E402
from app.services.object_storage import (  # noqa: E402
    NeonObjectStorage,
    get_object_storage,
    normalize_object_key,
)

EXPECTED_DEV_ENDPOINT_PREFIX = "ep-lively-sea-bs56qq63"
EXPECTED_PROD_ENDPOINT_PREFIX = "ep-soft-morning-bsy4cnuw"
EXPECTED_BUCKET = "constructsafe-ai"


@dataclass(frozen=True)
class SyncItem:
    category: str
    record_id: str
    object_key: str
    local_path: Path | None
    content_type: str
    exists_locally: bool
    size_bytes: int = 0
    sha256: str = ""
    note: str = ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _resolve_safe(base_dir: Path, relative_name: str) -> Path:
    base_resolved = base_dir.resolve()
    clean = normalize_object_key(relative_name)
    candidate = (base_resolved / clean).resolve()
    try:
        candidate.relative_to(base_resolved)
    except ValueError as exc:
        raise ValueError(f"Path escapes storage root: {relative_name!r}") from exc
    return candidate


def _assert_safe_dev_target(cfg: Settings) -> None:
    parsed = make_url(cfg.database_url)
    host = parsed.host or ""
    prefix = host.split("-pooler")[0].split(".")[0] if host else ""
    if prefix == EXPECTED_PROD_ENDPOINT_PREFIX:
        raise RuntimeError("ABORT: DATABASE_URL points to PRODUCTION branch.")
    if prefix != EXPECTED_DEV_ENDPOINT_PREFIX or parsed.database != "neondb":
        raise RuntimeError(
            "ABORT: DATABASE_URL does not match constructsafe-development (br-blue-field-bsjqo7ga / neondb)."
        )
    if cfg.storage_backend != "neon":
        raise RuntimeError("ABORT: STORAGE_BACKEND must be 'neon'.")
    if (cfg.neon_storage_bucket or "").strip() != EXPECTED_BUCKET:
        raise RuntimeError(f"ABORT: NEON_STORAGE_BUCKET must be '{EXPECTED_BUCKET}'.")


def build_manifest(cfg: Settings) -> list[SyncItem]:
    """Build a read-only manifest of DB-referenced local files and checksums."""
    upload_dir = cfg.resolve_path(cfg.video_upload_dir)
    jobs_dir = cfg.resolve_path(cfg.worker_output_dir)
    reports_dir = cfg.resolve_path(cfg.report_storage_dir)

    items: list[SyncItem] = []
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text("SET TRANSACTION READ ONLY"))
            with Session(bind=conn) as db:
                videos = db.execute(select(Video).order_by(Video.uploaded_at, Video.id)).scalars().all()
                for v in videos:
                    key = normalize_object_key(f"raw/uploads/{v.storage_path}")
                    fp = _resolve_safe(upload_dir, v.storage_path)
                    if fp.is_file():
                        items.append(
                            SyncItem(
                                category="raw_video",
                                record_id=str(v.id),
                                object_key=key,
                                local_path=fp,
                                content_type=v.content_type or "video/mp4",
                                exists_locally=True,
                                size_bytes=fp.stat().st_size,
                                sha256=_sha256_file(fp),
                            )
                        )
                    else:
                        items.append(
                            SyncItem(
                                category="raw_video",
                                record_id=str(v.id),
                                object_key=key,
                                local_path=fp,
                                content_type=v.content_type or "video/mp4",
                                exists_locally=False,
                                note=f"missing_local:{v.source_filename}",
                            )
                        )

                jobs = (
                    db.execute(
                        select(ProcessingJob)
                        .where(ProcessingJob.status == "COMPLETED")
                        .order_by(ProcessingJob.created_at, ProcessingJob.id)
                    )
                    .scalars()
                    .all()
                )
                for j in jobs:
                    # Normalize 32-char hex or UUID to hyphenated UUID directory name on disk.
                    job_uuid = str(UUID(str(j.id)))
                    job_root = _resolve_safe(jobs_dir, job_uuid)
                    for filename, category, ctype in (
                        ("detections.json", "detections_json", "application/json"),
                        ("annotated.mp4", "annotated_video", "video/mp4"),
                    ):
                        key = normalize_object_key(f"processed/jobs/{job_uuid}/{filename}")
                        candidates = (
                            sorted(job_root.glob(f"attempt_*/{filename}")) if job_root.is_dir() else []
                        )
                        if candidates:
                            fp = candidates[-1].resolve()
                            fp.relative_to(job_root.resolve())
                            items.append(
                                SyncItem(
                                    category=category,
                                    record_id=job_uuid,
                                    object_key=key,
                                    local_path=fp,
                                    content_type=ctype,
                                    exists_locally=True,
                                    size_bytes=fp.stat().st_size,
                                    sha256=_sha256_file(fp),
                                )
                            )
                        else:
                            items.append(
                                SyncItem(
                                    category=category,
                                    record_id=job_uuid,
                                    object_key=key,
                                    local_path=None,
                                    content_type=ctype,
                                    exists_locally=False,
                                    note="missing_local_artifact",
                                )
                            )

                reports = db.execute(select(Report).order_by(Report.created_at, Report.id)).scalars().all()
                for r in reports:
                    if not r.storage_filename:
                        items.append(
                            SyncItem(
                                category="report",
                                record_id=str(r.id),
                                object_key="",
                                local_path=None,
                                content_type=r.content_type or "application/octet-stream",
                                exists_locally=False,
                                note="null_storage_filename",
                            )
                        )
                        continue
                    key = normalize_object_key(f"processed/reports/{r.storage_filename}")
                    fp = _resolve_safe(reports_dir, r.storage_filename)
                    default_ctype = "application/pdf" if r.output_format == "PDF" else "text/csv; charset=utf-8"
                    if fp.is_file():
                        items.append(
                            SyncItem(
                                category="report",
                                record_id=str(r.id),
                                object_key=key,
                                local_path=fp,
                                content_type=r.content_type or default_ctype,
                                exists_locally=True,
                                size_bytes=fp.stat().st_size,
                                sha256=_sha256_file(fp),
                            )
                        )
                    else:
                        items.append(
                            SyncItem(
                                category="report",
                                record_id=str(r.id),
                                object_key=key,
                                local_path=fp,
                                content_type=r.content_type or default_ctype,
                                exists_locally=False,
                                note="missing_local_report",
                            )
                        )
            conn.rollback()
    finally:
        dispose_engine()

    # Check for duplicate destination keys
    seen_keys: set[str] = set()
    for item in items:
        if not item.object_key:
            continue
        if item.object_key in seen_keys:
            raise RuntimeError(f"Duplicate object key detected in manifest: {item.object_key}")
        seen_keys.add(item.object_key)

    return items


def _head_object(store: NeonObjectStorage, object_key: str) -> dict[str, Any] | None:
    try:
        return store._client.head_object(Bucket=store.bucket_name, Key=object_key)  # type: ignore[attr-defined]
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise


def _remote_sha256_matches(store: NeonObjectStorage, item: SyncItem) -> tuple[bool, int]:
    with tempfile.TemporaryDirectory(prefix="cs_verify_") as td:
        tmp_file = Path(td) / "obj.bin"
        store.download_file(item.object_key, tmp_file)
        actual_size = tmp_file.stat().st_size
        actual_sha = _sha256_file(tmp_file)
        return (actual_size == item.size_bytes and actual_sha == item.sha256), actual_size


def _process_item(
    store: NeonObjectStorage,
    item: SyncItem,
    *,
    execute: bool,
    verify: bool,
) -> dict[str, Any]:
    if not item.exists_locally or item.local_path is None:
        return {
            "key": item.object_key,
            "category": item.category,
            "status": "missing_local",
            "bytes": 0,
            "note": item.note,
        }

    head = _head_object(store, item.object_key)
    if head is not None:
        remote_len = int(head.get("ContentLength", -1))
        if remote_len == item.size_bytes:
            matched, _ = _remote_sha256_matches(store, item)
            if matched:
                return {
                    "key": item.object_key,
                    "category": item.category,
                    "status": "skipped_identical",
                    "bytes": item.size_bytes,
                    "verified": True,
                }
        return {
            "key": item.object_key,
            "category": item.category,
            "status": "conflict",
            "bytes": item.size_bytes,
            "note": f"remote_exists_different_content(remote_len={remote_len}, local_len={item.size_bytes})",
        }

    if not execute:
        return {
            "key": item.object_key,
            "category": item.category,
            "status": "would_upload",
            "bytes": item.size_bytes,
        }

    store.put_file(item.local_path, item.object_key, content_type=item.content_type)
    verified = False
    if verify:
        post_head = _head_object(store, item.object_key)
        if post_head is None or int(post_head.get("ContentLength", -1)) != item.size_bytes:
            raise RuntimeError(f"HEAD size mismatch after upload: {item.object_key}")
        matched, dl_size = _remote_sha256_matches(store, item)
        if not matched:
            raise RuntimeError(
                f"SHA-256 verification failed after upload: {item.object_key} (dl_size={dl_size})"
            )
        verified = True

    return {
        "key": item.object_key,
        "category": item.category,
        "status": "uploaded",
        "bytes": item.size_bytes,
        "verified": verified,
    }


def _presigned_smoke_check(store: NeonObjectStorage, items: list[SyncItem]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for target_cat in ("annotated_video", "report"):
        cand = next((i for i in items if i.category == target_cat and i.exists_locally), None)
        if cand is None:
            out[target_cat] = {"status": "none_available"}
            continue
        url = store.presigned_get_url(cand.object_key, expires_in=300)
        assert url and url.startswith("https://")
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=30) as resp:
            h = hashlib.sha256()
            total = 0
            while True:
                chunk = resp.read(1024 * 1024)
                if not chunk:
                    break
                h.update(chunk)
                total += len(chunk)
            out[target_cat] = {
                "object_key": cand.object_key,
                "http_status": resp.status,
                "bytes_read": total,
                "sha256_match": h.hexdigest() == cand.sha256,
            }
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync DB-referenced local files to Neon Object Storage.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Inspect manifest and collisions without uploading.")
    group.add_argument("--execute", action="store_true", help="Upload available non-conflicting files.")
    parser.add_argument("--verify", action="store_true", help="Verify uploaded objects via HEAD + SHA-256 download.")
    parser.add_argument("--max-workers", type=int, default=3, help="Concurrent upload workers (default: 3).")
    args = parser.parse_args()

    os.environ.setdefault("STORAGE_BACKEND", "neon")
    cfg = get_settings()
    _assert_safe_dev_target(cfg)
    store = get_object_storage(cfg)
    if not isinstance(store, NeonObjectStorage):
        raise RuntimeError("Expected NeonObjectStorage instance.")

    items = build_manifest(cfg)
    available = [i for i in items if i.exists_locally]
    missing = [i for i in items if not i.exists_locally]
    by_cat: dict[str, int] = {}
    for i in available:
        by_cat[i.category] = by_cat.get(i.category, 0) + 1

    print(f"MANIFEST_TOTAL_REFS: {len(items)}")
    print(f"MANIFEST_AVAILABLE: {len(available)} {by_cat}")
    print(f"MANIFEST_MISSING: {len(missing)}")
    for m in missing:
        print(f"  MISSING: {m.category} {m.object_key} ({m.note})")
    print(f"MANIFEST_TOTAL_BYTES: {sum(i.size_bytes for i in available)}")

    results: list[dict[str, Any]] = []
    failed: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=max(1, min(args.max_workers, 4))) as pool:
        future_map = {
            pool.submit(_process_item, store, item, execute=args.execute, verify=args.verify): item
            for item in items
        }
        for fut in as_completed(future_map):
            item = future_map[fut]
            try:
                results.append(fut.result())
            except Exception as exc:
                failed.append({"key": item.object_key, "category": item.category, "error": str(exc)[:300]})

    counts: dict[str, int] = {}
    uploaded_bytes = 0
    verified_count = 0
    conflicts: list[dict[str, Any]] = []
    for r in results:
        st = r["status"]
        counts[st] = counts.get(st, 0) + 1
        if st == "uploaded":
            uploaded_bytes += r["bytes"]
        if r.get("verified"):
            verified_count += 1
        if st == "conflict":
            conflicts.append(r)

    print("=== SYNC SUMMARY ===")
    print("STATUS_COUNTS:", counts)
    print("UPLOADED_BYTES:", uploaded_bytes)
    print("VERIFIED_SHA256_COUNT:", verified_count)
    print("FAILED_COUNT:", len(failed))
    if conflicts:
        print("CONFLICTS:", conflicts)
    if failed:
        print("FAILED_ITEMS:", failed)

    if args.execute and args.verify and not failed and not conflicts:
        print("=== PRESIGNED GET VERIFICATION ===")
        print(_presigned_smoke_check(store, items))

    return 0 if (not failed and not conflicts) else 2


if __name__ == "__main__":
    raise SystemExit(main())
