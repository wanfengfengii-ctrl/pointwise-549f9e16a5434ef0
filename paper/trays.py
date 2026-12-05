from uuid import uuid4


def initialize_trays(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS tray_sheets (
            sheet_id TEXT PRIMARY KEY,
            tray_id TEXT NOT NULL,
            slot INTEGER NOT NULL,
            position INTEGER NOT NULL,
            body TEXT NOT NULL,
            body_sha256 TEXT NOT NULL,
            mark TEXT UNIQUE,
            clip TEXT UNIQUE,
            UNIQUE (tray_id, slot)
        ) WITHOUT ROWID
    ''')


def register_landed_sheet(connection, feed):
    tray_id = feed['tray_id']
    slot = connection.execute(
        'SELECT COALESCE(MAX(slot), 0) + 1 FROM tray_sheets WHERE tray_id = ?', (tray_id,)
    ).fetchone()[0]
    sheet_id = f'sheet-{uuid4().hex}'
    connection.execute('''
        INSERT INTO tray_sheets (sheet_id, tray_id, slot, position, body, body_sha256, mark, clip)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (sheet_id, tray_id, slot, feed['position'], feed['body'], feed['body_sha256'],
          feed['mark'], feed['clip']))
    return sheet_id


def scan_tray(connection, tray_id):
    rows = connection.execute('SELECT * FROM tray_sheets WHERE tray_id = ? ORDER BY slot', (tray_id,))
    return [dict(row) for row in rows]


def get_scanned_sheet(connection, sheet_id):
    row = connection.execute('SELECT * FROM tray_sheets WHERE sheet_id = ?', (sheet_id,)).fetchone()
    return dict(row) if row is not None else None


def remove_sheet(connection, sheet_id):
    connection.execute('DELETE FROM tray_sheets WHERE sheet_id = ?', (sheet_id,))


def clip_in_tray(connection, clip):
    return connection.execute('SELECT 1 FROM tray_sheets WHERE clip = ?', (clip,)).fetchone() is not None


def reorder_tray(connection, tray_id, movement):
    sheets = scan_tray(connection, tray_id)
    if movement == 'keep':
        return sheets
    if movement == 'reverse':
        sheets.reverse()
    elif movement == 'rotate':
        sheets = sheets[1:] + sheets[:1]
    else:
        raise ValueError('invalid_tray_movement')
    connection.execute('UPDATE tray_sheets SET slot = -slot WHERE tray_id = ?', (tray_id,))
    connection.executemany('UPDATE tray_sheets SET slot = ? WHERE sheet_id = ?',
                           ((slot, sheet['sheet_id']) for slot, sheet in enumerate(sheets, 1)))
    return scan_tray(connection, tray_id)
