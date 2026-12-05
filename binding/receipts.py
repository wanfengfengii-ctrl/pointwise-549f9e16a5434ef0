from uuid import uuid4


def initialize_receipts(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS binding_receipts (
            receipt_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL,
            UNIQUE (job_id, position),
            FOREIGN KEY (job_id, position) REFERENCES accepted_pages (job_id, position)
        ) WITHOUT ROWID
    ''')


def find_receipt(connection, job_id, sheet_id):
    row = connection.execute('''
        SELECT a.job_id, a.position, a.sheet_id, a.request_id, a.action_id, a.landing_id,
               r.receipt_id
        FROM binding_receipts AS r JOIN accepted_pages AS a USING (job_id, position)
        WHERE a.job_id = ? AND a.sheet_id = ?
    ''', (job_id, sheet_id)).fetchone()
    if row is None:
        return None
    return {
        'status': 'accepted',
        'receipt_id': row['receipt_id'],
        'job_id': row['job_id'],
        'position': row['position'],
        'source': {key: row[key] for key in ('sheet_id', 'request_id', 'action_id', 'landing_id')},
    }


def save_receipt(connection, job_id, position, sheet_id):
    connection.execute('INSERT INTO binding_receipts VALUES (?, ?, ?)',
                       (f'receipt-{uuid4().hex}', job_id, position))
    return find_receipt(connection, job_id, sheet_id)
