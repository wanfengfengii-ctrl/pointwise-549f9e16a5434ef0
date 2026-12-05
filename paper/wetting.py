def initialize_wetting(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS wet_takes (
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            sheet_id TEXT NOT NULL UNIQUE,
            request_id TEXT NOT NULL,
            action_id TEXT NOT NULL UNIQUE,
            landing_id TEXT NOT NULL UNIQUE,
            PRIMARY KEY (job_id, position)
        ) WITHOUT ROWID
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS wet_pulps (
            request_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            sheet_id TEXT NOT NULL UNIQUE,
            print_request_id TEXT NOT NULL,
            action_id TEXT NOT NULL UNIQUE,
            landing_id TEXT NOT NULL UNIQUE
        ) WITHOUT ROWID
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS sheet_departures (
            sheet_id TEXT PRIMARY KEY,
            kind TEXT NOT NULL CHECK (kind IN ('collected', 'pulped')),
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            request_id TEXT NOT NULL
        ) WITHOUT ROWID
    ''')


def get_departure(connection, sheet_id):
    row = connection.execute(
        'SELECT * FROM sheet_departures WHERE sheet_id = ?', (sheet_id,)).fetchone()
    return dict(row) if row is not None else None


def get_take_by_position(connection, job_id, position):
    row = connection.execute(
        'SELECT * FROM wet_takes WHERE job_id = ? AND position = ?', (job_id, position)).fetchone()
    return dict(row) if row is not None else None


def get_take_by_sheet(connection, sheet_id):
    row = connection.execute(
        'SELECT * FROM wet_takes WHERE sheet_id = ?', (sheet_id,)).fetchone()
    return dict(row) if row is not None else None


def take_sheet(connection, sheet, job_id, origin):
    departure = get_departure(connection, sheet['sheet_id'])
    if departure is not None:
        raise ValueError('sheet_already_departed')
    taken = get_take_by_position(connection, job_id, sheet['position'])
    if taken is not None:
        raise ValueError('position_occupied')
    connection.execute('''
        INSERT INTO wet_takes (job_id, position, sheet_id, request_id, action_id, landing_id)
        VALUES (?, ?, ?, ?, ?, ?)
    ''', (job_id, sheet['position'], sheet['sheet_id'], origin['request_id'],
          origin['action_id'], origin['landing_id']))
    connection.execute('''
        INSERT INTO sheet_departures (sheet_id, kind, job_id, position, request_id)
        VALUES (?, 'collected', ?, ?, ?)
    ''', (sheet['sheet_id'], job_id, sheet['position'], origin['request_id']))
    return get_take_by_sheet(connection, sheet['sheet_id'])


def get_pulp(connection, request_id):
    row = connection.execute(
        'SELECT * FROM wet_pulps WHERE request_id = ?', (request_id,)).fetchone()
    return dict(row) if row is not None else None


def record_pulp(connection, request_id, job_id, sheet, origin):
    departure = get_departure(connection, sheet['sheet_id'])
    if departure is not None:
        raise ValueError('sheet_already_departed')
    connection.execute('''
        INSERT INTO wet_pulps
            (request_id, job_id, position, sheet_id, print_request_id, action_id, landing_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    ''', (request_id, job_id, sheet['position'], sheet['sheet_id'], origin['request_id'],
          origin['action_id'], origin['landing_id']))
    connection.execute('''
        INSERT INTO sheet_departures (sheet_id, kind, job_id, position, request_id)
        VALUES (?, 'pulped', ?, ?, ?)
    ''', (sheet['sheet_id'], job_id, sheet['position'], request_id))
    return get_pulp(connection, request_id)


def pulp_result(record):
    return {
        'status': 'pulped',
        'request_id': record['request_id'],
        'job_id': record['job_id'],
        'position': record['position'],
        'source': {
            'sheet_id': record['sheet_id'],
            'request_id': record['print_request_id'],
            'action_id': record['action_id'],
            'landing_id': record['landing_id'],
        },
    }
