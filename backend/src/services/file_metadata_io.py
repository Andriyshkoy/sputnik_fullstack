import codecs
from collections.abc import Callable, Iterator
from pathlib import Path

from src.domain import file_metadata as metadata_rules
from src.models import StoredFile

METADATA_CHUNK_SIZE = 64 * 1024
TEXT_LINE_BREAKS = metadata_rules.TEXT_LINE_BREAKS
TextMetadataCounts = metadata_rules.TextMetadataCounts
consume_text_metadata = metadata_rules.consume_text_metadata


def iter_file_chunks(path: Path, chunk_size: int | None = None) -> Iterator[bytes]:
    read_size = chunk_size or METADATA_CHUNK_SIZE
    with path.open("rb") as file_obj:
        while chunk := file_obj.read(read_size):
            yield chunk


def read_text_metadata(
    path: Path,
    *,
    chunk_size: int = METADATA_CHUNK_SIZE,
    chunk_reader: Callable[[Path, int | None], Iterator[bytes]] = iter_file_chunks,
) -> dict[str, int]:
    decoder_factory = codecs.getincrementaldecoder("utf-8")
    decoder = decoder_factory(errors="ignore")
    counts = metadata_rules.TextMetadataCounts()

    for chunk in chunk_reader(path, chunk_size):
        metadata_rules.consume_text_metadata(decoder.decode(chunk), counts)

    metadata_rules.consume_text_metadata(decoder.decode(b"", final=True), counts)
    return metadata_rules.text_metadata_from_counts(counts)


def count_bytes_pattern(
    path: Path,
    pattern: bytes,
    *,
    chunk_size: int = METADATA_CHUNK_SIZE,
    chunk_reader: Callable[[Path, int | None], Iterator[bytes]] = iter_file_chunks,
) -> int:
    return metadata_rules.count_bytes_pattern_in_chunks(
        chunk_reader(path, chunk_size),
        pattern,
    )


def build_file_metadata(
    file_item: StoredFile,
    stored_path: Path,
    *,
    chunk_size: int = METADATA_CHUNK_SIZE,
    text_metadata_reader: Callable[[Path], dict[str, int]] | None = None,
    pattern_counter: Callable[[Path, bytes], int] | None = None,
) -> dict[str, int | str]:
    if file_item.mime_type.startswith("text/"):
        reader = text_metadata_reader or (
            lambda path: read_text_metadata(path, chunk_size=chunk_size)
        )
        return metadata_rules.build_file_metadata(
            original_name=file_item.original_name,
            size=file_item.size,
            mime_type=file_item.mime_type,
            text_metadata=reader(stored_path),
        )

    if file_item.mime_type == "application/pdf":
        counter = pattern_counter or (
            lambda path, pattern: count_bytes_pattern(
                path,
                pattern,
                chunk_size=chunk_size,
            )
        )
        return metadata_rules.build_file_metadata(
            original_name=file_item.original_name,
            size=file_item.size,
            mime_type=file_item.mime_type,
            page_marker_count=counter(stored_path, b"/Type /Page"),
        )

    return metadata_rules.build_file_metadata(
        original_name=file_item.original_name,
        size=file_item.size,
        mime_type=file_item.mime_type,
    )
