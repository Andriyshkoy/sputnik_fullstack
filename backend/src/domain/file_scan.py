from dataclasses import dataclass
from pathlib import Path

SUSPICIOUS_EXTENSIONS = frozenset({".exe", ".bat", ".cmd", ".sh", ".js"})
MAX_CLEAN_FILE_SIZE_BYTES = 10 * 1024 * 1024
PDF_COMPATIBLE_MIME_TYPES = frozenset({"application/pdf", "application/octet-stream"})


@dataclass(frozen=True)
class FileScanResult:
    status: str
    details: str
    requires_attention: bool


def scan_reasons(
    *,
    original_name: str,
    mime_type: str,
    size: int,
) -> tuple[str, ...]:
    reasons: list[str] = []
    extension = Path(original_name).suffix.lower()

    if extension in SUSPICIOUS_EXTENSIONS:
        reasons.append(f"suspicious extension {extension}")

    if size > MAX_CLEAN_FILE_SIZE_BYTES:
        reasons.append("file is larger than 10 MB")

    if extension == ".pdf" and mime_type not in PDF_COMPATIBLE_MIME_TYPES:
        reasons.append("pdf extension does not match mime type")

    return tuple(reasons)


def scan_file(
    *,
    original_name: str,
    mime_type: str,
    size: int,
) -> FileScanResult:
    reasons = scan_reasons(
        original_name=original_name,
        mime_type=mime_type,
        size=size,
    )
    return FileScanResult(
        status="suspicious" if reasons else "clean",
        details=", ".join(reasons) if reasons else "no threats found",
        requires_attention=bool(reasons),
    )
