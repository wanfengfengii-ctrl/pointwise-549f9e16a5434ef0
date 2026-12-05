def initialize_pages(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS accepted_pages (
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            sheet_id TEXT NOT NULL UNIQUE,
            request_id TEXT NOT NULL,
            action_id TEXT NOT NULL UNIQUE,
            landing_id TEXT NOT NULL UNIQUE,
            PRIMARY KEY (job_id, position)
        ) WITHOUT ROWID
    ''')


def get_accepted_page(connection, job_id, position):
    row = connection.execute('''
        SELECT * FROM accepted_pages WHERE job_id = ? AND position = ?
    ''', (job_id, position)).fetchone()
    return dict(row) if row is not None else None


def list_accepted_pages(connection, job_id):
    rows = connection.execute('''
        SELECT a.*, r.receipt_id FROM accepted_pages AS a
        JOIN binding_receipts AS r USING (job_id, position)
        WHERE a.job_id = ? ORDER BY a.position
    ''', (job_id,))
    return [dict(row) for row in rows]


def accept_page(connection, job_id, position, sheet_id, origin):
    connection.execute('''
        INSERT INTO accepted_pages (job_id, position, sheet_id, request_id, action_id, landing_id)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (job_id, position, sheet_id, origin['request_id'], origin['action_id'], origin['landing_id']))
