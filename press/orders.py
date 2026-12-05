from uuid import uuid4


class RequestConflict(ValueError):
    pass


def initialize_orders(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS press_orders (
            request_id TEXT PRIMARY KEY,
            job_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position > 0),
            purpose TEXT NOT NULL CHECK (purpose IN ('proof', 'production')),
            current_number INTEGER NOT NULL DEFAULT 0
        ) WITHOUT ROWID
    ''')
    connection.execute('''
        CREATE TABLE IF NOT EXISTS press_attempts (
            request_id TEXT NOT NULL REFERENCES press_orders(request_id),
            number INTEGER NOT NULL CHECK (number > 0),
            action_id TEXT NOT NULL UNIQUE,
            state TEXT NOT NULL CHECK (state IN ('running', 'pending', 'landed', 'unlanded')),
            landing_id TEXT UNIQUE,
            mark TEXT UNIQUE,
            PRIMARY KEY (request_id, number),
            CHECK ((state = 'landed') = (landing_id IS NOT NULL)),
            CHECK (state = 'landed' OR mark IS NULL)
        ) WITHOUT ROWID
    ''')


def claim_order(connection, request_id, job_id, position, purpose):
    current = get_order(connection, request_id)
    if current is not None:
        original = current['job_id'], current['position'], current['purpose']
        if original != (job_id, position, purpose):
            raise RequestConflict('request_parameters_changed')
        return current
    connection.execute('''
        INSERT INTO press_orders (request_id, job_id, position, purpose)
        VALUES (?, ?, ?, ?)
    ''', (request_id, job_id, position, purpose))
    return get_order(connection, request_id)


def get_order(connection, request_id):
    row = connection.execute('''
        SELECT o.request_id, o.job_id, o.position, o.purpose, o.current_number,
               a.action_id, a.state, a.landing_id, a.mark
        FROM press_orders AS o
        LEFT JOIN press_attempts AS a
          ON a.request_id = o.request_id AND a.number = o.current_number
        WHERE o.request_id = ?
    ''', (request_id,)).fetchone()
    return dict(row) if row is not None else None


def begin_attempt(connection, request_id):
    order = get_order(connection, request_id)
    if order is None:
        raise KeyError('unknown_request')
    if order['state'] not in (None, 'unlanded'):
        return order
    number = order['current_number'] + 1
    connection.execute('''
        INSERT INTO press_attempts (request_id, number, action_id, state)
        VALUES (?, ?, ?, 'running')
    ''', (request_id, number, f'action-{uuid4().hex}'))
    connection.execute('UPDATE press_orders SET current_number = ? WHERE request_id = ?',
                       (number, request_id))
    return get_order(connection, request_id)


def record_outcome(connection, request_id, action_id, outcome):
    if outcome['action_id'] != action_id:
        raise ValueError('outcome_action_mismatch')
    state = outcome['status']
    if state not in ('pending', 'landed', 'unlanded'):
        raise ValueError('invalid_outcome')
    connection.execute('''
        UPDATE press_attempts SET state = ?, landing_id = ?, mark = ?
        WHERE request_id = ? AND action_id = ? AND state IN ('running', 'pending')
    ''', (state, outcome.get('landing_id'), outcome.get('mark'), request_id, action_id))
    return get_order(connection, request_id)


def find_landing_by_mark(connection, mark):
    if mark is None:
        return None
    row = connection.execute('''
        SELECT o.job_id, o.position, o.purpose, o.request_id, a.action_id, a.landing_id
        FROM press_attempts AS a JOIN press_orders AS o
          ON o.request_id = a.request_id AND o.current_number = a.number
        WHERE a.mark = ? AND a.state = 'landed'
    ''', (mark,)).fetchone()
    return dict(row) if row is not None else None
