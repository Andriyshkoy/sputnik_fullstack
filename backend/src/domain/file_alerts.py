from dataclasses import dataclass

from src.domain.processing_jobs import terminal_alert_dedupe_key


@dataclass(frozen=True)
class TerminalAlertDraft:
    level: str
    message: str
    dedupe_key: str


def terminal_alert_payload(
    *,
    processing_status: str,
    requires_attention: bool,
    scan_details: str | None,
) -> tuple[str, str]:
    if processing_status == "failed":
        return "critical", "File processing failed"
    if requires_attention:
        return "warning", f"File requires attention: {scan_details}"
    return "info", "File processed successfully"


def terminal_alert_draft(
    *,
    file_id: str,
    processing_status: str,
    requires_attention: bool,
    scan_details: str | None,
) -> TerminalAlertDraft:
    level, message = terminal_alert_payload(
        processing_status=processing_status,
        requires_attention=requires_attention,
        scan_details=scan_details,
    )
    return TerminalAlertDraft(
        level=level,
        message=message,
        dedupe_key=terminal_alert_dedupe_key(file_id),
    )
