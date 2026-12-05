from release.records import get_book_by_number


def read_book(workspace, book_no):
    if not isinstance(book_no, str) or not book_no.strip():
        raise ValueError('invalid_book_no')
    with workspace.open('binding') as connection:
        manifest = get_book_by_number(connection, book_no)
    if manifest is None:
        raise KeyError('unknown_book')
    return manifest
