import json

from edition.layout import assign_page_positions


def initialize_revisions(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS revisions (
            revision_id TEXT PRIMARY KEY,
            pages_json TEXT NOT NULL
        ) WITHOUT ROWID
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS editions (
            edition_id TEXT PRIMARY KEY,
            revision_id TEXT NOT NULL REFERENCES revisions(revision_id)
        ) WITHOUT ROWID
    ''')


def save_revision(connection, revision_id, pages):
    if not isinstance(revision_id, str) or not revision_id.strip():
        raise ValueError('invalid_revision_id')
    assign_page_positions(pages)
    connection.execute('''
        INSERT INTO revisions (revision_id, pages_json) VALUES (?, ?)
        ON CONFLICT (revision_id) DO UPDATE SET pages_json = excluded.pages_json
    ''', (revision_id, json.dumps(pages, ensure_ascii=False)))
    return {'revision_id': revision_id, 'pages': pages}


def get_revision(connection, revision_id):
    row = connection.execute(
        'SELECT pages_json FROM revisions WHERE revision_id = ?', (revision_id,)
    ).fetchone()
    if row is None:
        raise KeyError('missing_revision')
    return {'revision_id': revision_id, 'pages': json.loads(row['pages_json'])}


def freeze_revision(connection, revision_id, edition_id):
    get_revision(connection, revision_id)
    connection.execute(
        'INSERT INTO editions (edition_id, revision_id) VALUES (?, ?)',
        (edition_id, revision_id),
    )
    return edition_id
