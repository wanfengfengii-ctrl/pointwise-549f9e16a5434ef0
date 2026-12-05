import json


def initialize_books(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS books (
            book_no TEXT PRIMARY KEY,
            job_id TEXT NOT NULL UNIQUE,
            manifest_json TEXT NOT NULL
        ) WITHOUT ROWID
    ''')


def get_book_by_job(connection, job_id):
    row = connection.execute('SELECT manifest_json FROM books WHERE job_id = ?', (job_id,)).fetchone()
    return json.loads(row['manifest_json']) if row is not None else None


def get_book_by_number(connection, book_no):
    row = connection.execute('SELECT manifest_json FROM books WHERE book_no = ?', (book_no,)).fetchone()
    return json.loads(row['manifest_json']) if row is not None else None


def store_book(connection, manifest):
    connection.execute('INSERT INTO books (book_no, job_id, manifest_json) VALUES (?, ?, ?)', (
        manifest['book_no'], manifest['job_id'], json.dumps(manifest, ensure_ascii=False),
    ))
    return manifest
