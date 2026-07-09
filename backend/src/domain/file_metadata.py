from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePath

TEXT_LINE_BREAKS = frozenset(
    {"\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"}
)

MetadataValue = int | str
FileMetadata = dict[str, MetadataValue]


@dataclass
class TextMetadataCounts:
    char_count: int = 0
    line_break_count: int = 0
    ended_with_line_break: bool = False
    previous_cr: bool = False


def consume_text_metadata(text: str, counts: TextMetadataCounts) -> None:
    for char in text:
        counts.char_count += 1

        if char == "\n":
            if counts.previous_cr:
                counts.previous_cr = False
            else:
                counts.line_break_count += 1
            counts.ended_with_line_break = True
        elif char == "\r":
            counts.line_break_count += 1
            counts.previous_cr = True
            counts.ended_with_line_break = True
        else:
            counts.previous_cr = False
            if char in TEXT_LINE_BREAKS:
                counts.line_break_count += 1
                counts.ended_with_line_break = True
            else:
                counts.ended_with_line_break = False


def text_metadata_from_counts(counts: TextMetadataCounts) -> dict[str, int]:
    if counts.char_count == 0:
        line_count = 0
    elif counts.ended_with_line_break:
        line_count = counts.line_break_count
    else:
        line_count = counts.line_break_count + 1

    return {"line_count": line_count, "char_count": counts.char_count}


def count_bytes_pattern_in_chunks(chunks: Iterable[bytes], pattern: bytes) -> int:
    count = 0
    tail = b""
    tail_size = max(len(pattern) - 1, 0)

    for chunk in chunks:
        data = tail + chunk
        start = data.find(pattern)
        while start != -1:
            count += 1
            start = data.find(pattern, start + len(pattern))
        tail = data[-tail_size:] if tail_size else b""

    return count


def pdf_page_count(page_marker_count: int) -> int:
    return max(page_marker_count, 1)


def build_file_metadata(
    *,
    original_name: str,
    mime_type: str,
    size: int,
    text_metadata: dict[str, int] | None = None,
    page_marker_count: int | None = None,
) -> FileMetadata:
    metadata: FileMetadata = {
        "extension": PurePath(original_name).suffix.lower(),
        "size_bytes": size,
        "mime_type": mime_type,
    }

    if mime_type.startswith("text/") and text_metadata is not None:
        metadata.update(text_metadata)
    elif mime_type == "application/pdf" and page_marker_count is not None:
        metadata["approx_page_count"] = pdf_page_count(page_marker_count)

    return metadata
