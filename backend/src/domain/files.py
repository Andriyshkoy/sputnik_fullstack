from src.domain.errors import InvalidTitleError

FILE_TITLE_MIN_LENGTH = 1
FILE_TITLE_MAX_LENGTH = 255


def normalize_file_title(title: str) -> str:
    normalized_title = title.strip()
    if not (FILE_TITLE_MIN_LENGTH <= len(normalized_title) <= FILE_TITLE_MAX_LENGTH):
        raise InvalidTitleError()
    return normalized_title
