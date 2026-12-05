from edition.layout import assign_page_positions
from edition.revisions import freeze_revision


class JobConflict(ValueError):
    pass


def initialize_jobs(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS jobs (
            job_id TEXT PRIMARY KEY,
            edition_id TEXT NOT NULL UNIQUE REFERENCES editions(edition_id),
            pulpable INTEGER NOT NULL DEFAULT 0
        ) WITHOUT ROWID
    ''')
    columns = {row['name'] for row in connection.execute('PRAGMA table_info(jobs)')}
    if 'pulpable' not in columns:
        connection.execute('ALTER TABLE jobs ADD COLUMN pulpable INTEGER NOT NULL DEFAULT 0')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS job_pages (
            job_id TEXT NOT NULL REFERENCES jobs(job_id),
            position INTEGER NOT NULL CHECK (position > 0),
            body TEXT NOT NULL,
            body_sha256 TEXT NOT NULL,
            PRIMARY KEY (job_id, position)
        ) WITHOUT ROWID
    ''')


def publish_job(connection, job_id, revision_id, pages, pulpable=None):
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError('invalid_job_id')
    if not isinstance(revision_id, str) or not revision_id.strip():
        raise ValueError('invalid_revision_id')
    if pulpable is not None and not isinstance(pulpable, bool):
        raise ValueError('invalid_pulpable')
    positions = assign_page_positions(pages)
    if connection.execute('SELECT 1 FROM jobs WHERE job_id = ?', (job_id,)).fetchone():
        raise JobConflict('job_already_exists')
    edition_id = freeze_revision(connection, revision_id, f'edition-{job_id}')
    connection.execute('INSERT INTO jobs VALUES (?, ?, ?)',
                       (job_id, edition_id, 1 if pulpable else 0))
    connection.executemany('''
        INSERT INTO job_pages (job_id, position, body, body_sha256)
        VALUES (?, ?, ?, ?)
    ''', ((job_id, page['position'], page['body'], page['body_sha256']) for page in positions))
    return get_job(connection, job_id)


def get_job(connection, job_id):
    header = connection.execute('''
        SELECT jobs.job_id, jobs.edition_id, editions.revision_id
        FROM jobs JOIN editions USING (edition_id) WHERE job_id = ?
    ''', (job_id,)).fetchone()
    if header is None:
        raise KeyError('unknown_job')
    pages = connection.execute('''
        SELECT position, body, body_sha256 FROM job_pages
        WHERE job_id = ? ORDER BY position
    ''', (job_id,))
    return {**dict(header), 'pages': [dict(page) for page in pages]}


def is_pulpable(connection, job_id):
    row = connection.execute(
        'SELECT pulpable FROM jobs WHERE job_id = ?', (job_id,)).fetchone()
    if row is None:
        raise KeyError('unknown_job')
    return bool(row['pulpable'])


def get_job_page(connection, job_id, position):
    if type(position) is not int or not 0 < position < 2**63:
        raise ValueError('invalid_position')
    row = connection.execute('''
        SELECT position, body, body_sha256 FROM job_pages
        WHERE job_id = ? AND position = ?
    ''', (job_id, position)).fetchone()
    if row is None:
        raise KeyError('unknown_job_page')
    return dict(row)


def list_job_ids(connection):
    return [row['job_id'] for row in connection.execute('SELECT job_id FROM jobs ORDER BY job_id')]
