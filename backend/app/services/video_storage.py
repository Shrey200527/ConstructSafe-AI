"""Safe validation and chunked disk storage for uploaded site videos."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from fastapi import UploadFile

from ..core.errors import AppAPIError

UPLOAD_CHUNK_SIZE_BYTES = 1024 * 1024  # 1 MiB

ACCEPTED_EXTENSION_MIME_MAP: dict[str, str] = {
    ".mp4": "video/mp4",
    ".avi": "video/x-msvideo",
    ".mov": "video/quicktime",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
}

ACCEPTED_EXTENSIONS: tuple[str, ...] = tuple(ACCEPTED_EXTENSION_MIME_MAP.keys())

ACCEPTED_MIME_TYPES: frozenset[str] = frozenset(
    {
        "video/mp4",
        "video/x-msvideo",
        "video/avi",
        "video/quicktime",
        "video/x-matroska",
        "video/webm",
    }
)

GENERIC_MIME_TYPES: frozenset[str] = frozenset(
    {
        "",
        "application/octet-stream",
    }
)

_ISOBMFF_BOX_TYPES: frozenset[bytes] = frozenset(
    {
        b"ftyp",
        b"moov",
        b"mdat",
        b"wide",
        b"free",
        b"skip",
    }
)

_EBML_HEADER = b"\x1a\x45\xdf\xa3"


@dataclass(frozen=True)
class StoredVideoFile:
    """Metadata describing a validated, streamed upload written to disk."""

    source_filename: str
    storage_filename: str
    absolute_path: Path
    content_type: str
    file_size_bytes: int


def sanitize_display_filename(raw_filename: str | None) -> str:
    """Return a clean basename with path components removed for safe metadata storage."""
    if not raw_filename:
        raise AppAPIError(
            status_code=400,
            code="INVALID_FILE",
            message="Uploaded file must include a valid filename.",
        )

    # Strip both POSIX and Windows directory separators to prevent path leaks/traversal.
    normalized = raw_filename.replace("\\", "/").strip()
    basename = normalized.rsplit("/", 1)[-1].strip()
    if not basename or basename in {".", ".."}:
        raise AppAPIError(
            status_code=400,
            code="INVALID_FILE",
            message="Uploaded file must include a valid filename.",
        )
    return basename[:255]


def validate_extension(filename: str) -> str:
    """Validate and return the lower-cased video file extension."""
    ext = Path(filename).suffix.lower()
    if ext not in ACCEPTED_EXTENSION_MIME_MAP:
        raise AppAPIError(
            status_code=415,
            code="UNSUPPORTED_MEDIA_TYPE",
            message=(
                "Unsupported video format. Accepted extensions: "
                + ", ".join(ACCEPTED_EXTENSIONS)
                + "."
            ),
            details={
                "received_extension": ext or None,
                "accepted_extensions": list(ACCEPTED_EXTENSIONS),
            },
        )
    return ext


def resolve_content_type(raw_content_type: str | None, extension: str) -> str:
    """Validate MIME type without blindly trusting it, allowing empty/octet-stream."""
    cleaned = (raw_content_type or "").split(";", 1)[0].strip().lower()
    canonical = ACCEPTED_EXTENSION_MIME_MAP[extension]

    if cleaned in GENERIC_MIME_TYPES:
        return canonical
    if cleaned in ACCEPTED_MIME_TYPES:
        return cleaned

    raise AppAPIError(
        status_code=415,
        code="UNSUPPORTED_MEDIA_TYPE",
        message=(
            "Unsupported video content type. Accepted formats: "
            + ", ".join(ACCEPTED_EXTENSIONS)
            + "."
        ),
        details={
            "received_content_type": cleaned,
            "accepted_extensions": list(ACCEPTED_EXTENSIONS),
        },
    )


def has_valid_video_signature(header: bytes, extension: str) -> bool:
    """Verify basic container magic bytes for the declared video extension."""
    if extension in {".mp4", ".mov"}:
        return len(header) >= 8 and header[4:8] in _ISOBMFF_BOX_TYPES
    if extension == ".avi":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"AVI "
    if extension in {".mkv", ".webm"}:
        return len(header) >= 4 and header[:4] == _EBML_HEADER
    return False


def generate_storage_filename(video_id: UUID, extension: str) -> str:
    """Generate a unique, traversal-proof server-side filename."""
    return f"{video_id.hex}{extension}"


def delete_uploaded_file(path: Path) -> None:
    """Best-effort cleanup of a written or partial upload file."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        # Never mask the original upload/database error during cleanup.
        pass


async def stream_upload_to_disk(
    *,
    upload: UploadFile,
    video_id: UUID,
    upload_dir: Path,
    max_file_size_bytes: int,
    chunk_size_bytes: int = UPLOAD_CHUNK_SIZE_BYTES,
) -> StoredVideoFile:
    """Validate and stream an UploadFile in chunks into `upload_dir`."""
    source_filename = sanitize_display_filename(upload.filename)
    extension = validate_extension(source_filename)
    content_type = resolve_content_type(upload.content_type, extension)

    upload_dir.mkdir(parents=True, exist_ok=True)
    resolved_dir = upload_dir.resolve()
    storage_filename = generate_storage_filename(video_id, extension)
    destination = (resolved_dir / storage_filename).resolve()

    if destination.parent != resolved_dir:
        raise AppAPIError(
            status_code=400,
            code="INVALID_FILE",
            message="Invalid upload destination path.",
        )

    total_bytes = 0
    header = bytearray()

    try:
        with destination.open("wb") as handle:
            while True:
                chunk = await upload.read(chunk_size_bytes)
                if not chunk:
                    break

                if len(header) < 12:
                    needed = 12 - len(header)
                    header.extend(chunk[:needed])

                total_bytes += len(chunk)
                if total_bytes > max_file_size_bytes:
                    raise AppAPIError(
                        status_code=413,
                        code="FILE_TOO_LARGE",
                        message=(
                            f"Video exceeds the maximum upload size of "
                            f"{max_file_size_bytes} bytes."
                        ),
                        details={
                            "max_file_size_bytes": max_file_size_bytes,
                            "received_file_size_bytes": total_bytes,
                        },
                    )

                handle.write(chunk)

        if total_bytes == 0:
            raise AppAPIError(
                status_code=400,
                code="INVALID_FILE",
                message="Uploaded video file is empty.",
            )

        if not has_valid_video_signature(bytes(header), extension):
            raise AppAPIError(
                status_code=400,
                code="INVALID_FILE",
                message=(
                    "Uploaded file content does not match the declared video format."
                ),
                details={"extension": extension},
            )
    except Exception:
        delete_uploaded_file(destination)
        raise

    return StoredVideoFile(
        source_filename=source_filename,
        storage_filename=storage_filename,
        absolute_path=destination,
        content_type=content_type,
        file_size_bytes=total_bytes,
    )
