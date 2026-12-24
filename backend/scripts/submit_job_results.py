"""Worker-side adapter: submit finalized results to the backend API.

[PROVISIONAL — AUTH REQUIRED BEFORE PRODUCTION/MERGE]
``POST /api/v1/jobs/{job_id}/results`` and ``/status`` currently have no
authentication. This script is intended for a trusted server-side worker
only — never call it from browser code or expose it publicly.

The worker pipeline (Member 1 detection -> Member 2 safety intelligence)
is expected to produce either:

* a full ``JobResultsRequest`` envelope JSON (has a top-level ``result``
  key), submitted verbatim; or
* a bare ``SafetyIntelligencePipeline.finalize()`` output dict
  (``{video_id, incidents, safety_score, risk_assessments}``), wrapped into
  the envelope using ``--coverage-verified`` / ``--coverage-unverified``
  and ``--frames-processed``.

Examples::

    # Bare finalize() output — envelope fields supplied explicitly
    python backend/scripts/submit_job_results.py \
        --job-id 34491223-ad9c-442e-aa5e-004f2d637659 \
        --file finalize_output.json \
        --coverage-unverified --frames-processed 200

    # Full JobResultsRequest envelope — submitted as-is
    python backend/scripts/submit_job_results.py \
        --job-id 34491223-ad9c-442e-aa5e-004f2d637659 \
        --file results_envelope.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from uuid import UUID

import httpx

DEFAULT_API_BASE_URL = "http://127.0.0.1:8000"
WORKER_TOKEN_ENV = "WORKER_API_TOKEN"


def is_full_envelope(payload: object) -> bool:
    """Return True when `payload` already looks like a JobResultsRequest."""
    return isinstance(payload, dict) and "result" in payload


def build_envelope(
    finalize_output: dict,
    *,
    coverage_verified: bool,
    frames_processed: int,
) -> dict:
    """Wrap a bare ``finalize()`` output into a JobResultsRequest envelope."""
    if not isinstance(finalize_output, dict):
        raise TypeError("finalize() output must be a JSON object")
    return {
        "coverage_verified": coverage_verified,
        "frames_processed": frames_processed,
        "result": finalize_output,
    }


def load_payload(
    path: Path,
    *,
    coverage_verified: bool | None,
    frames_processed: int | None,
) -> dict:
    """Load a results JSON file and return a complete request envelope."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if is_full_envelope(payload):
        return payload
    if coverage_verified is None or frames_processed is None:
        raise ValueError(
            "Bare finalize() output requires --coverage-verified or "
            "--coverage-unverified and --frames-processed."
        )
    return build_envelope(
        payload,
        coverage_verified=coverage_verified,
        frames_processed=frames_processed,
    )


def submit_results(
    *,
    api_base_url: str,
    job_id: UUID,
    payload: dict,
    worker_token: str | None = None,
    transport: httpx.BaseTransport | None = None,
) -> httpx.Response:
    """POST the envelope to ``/api/v1/jobs/{job_id}/results``."""
    base = api_base_url.rstrip("/")
    headers: dict[str, str] = {}
    token = (worker_token or os.environ.get(WORKER_TOKEN_ENV) or "").strip()
    if token:
        headers["X-Worker-Token"] = token
    with httpx.Client(base_url=base, timeout=30.0, transport=transport) as client:
        return client.post(
            f"/api/v1/jobs/{job_id}/results",
            json=payload,
            headers=headers,
        )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--job-id", required=True, type=UUID)
    parser.add_argument("--file", required=True, type=Path)
    parser.add_argument("--api-base", default=DEFAULT_API_BASE_URL)
    parser.add_argument(
        "--token",
        default=None,
        help=f"Worker service token (defaults to ${WORKER_TOKEN_ENV}).",
    )
    coverage = parser.add_mutually_exclusive_group()
    coverage.add_argument(
        "--coverage-verified", dest="coverage_verified", action="store_true", default=None
    )
    coverage.add_argument(
        "--coverage-unverified",
        dest="coverage_verified",
        action="store_false",
        default=None,
    )
    parser.add_argument("--frames-processed", type=int)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        payload = load_payload(
            args.file,
            coverage_verified=args.coverage_verified,
            frames_processed=args.frames_processed,
        )
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    try:
        response = submit_results(
            api_base_url=args.api_base,
            job_id=args.job_id,
            payload=payload,
            worker_token=args.token,
        )
    except httpx.HTTPError as exc:
        print(f"error: could not reach backend at {args.api_base}: {exc}", file=sys.stderr)
        return 1

    print(f"HTTP {response.status_code}")
    try:
        print(json.dumps(response.json(), indent=2))
    except json.JSONDecodeError:
        print(response.text)
    return 0 if response.is_success else 1


if __name__ == "__main__":
    raise SystemExit(main())
