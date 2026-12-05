def initialize_feed(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS feed_actions (
            action_id TEXT PRIMARY KEY,
            tray_id TEXT NOT NULL,
            position INTEGER NOT NULL,
            body TEXT NOT NULL,
            body_sha256 TEXT NOT NULL,
            phase TEXT NOT NULL CHECK (phase IN ('fed', 'pressed', 'held', 'landed', 'unlanded')),
            held_from TEXT CHECK (held_from IN ('fed', 'pressed')),
            mark TEXT,
            clip TEXT UNIQUE,
            CHECK ((phase = 'held') = (held_from IS NOT NULL))
        ) WITHOUT ROWID
    ''')


def begin_feed(connection, action_id, tray_id, page, clip=None):
    existing = get_feed_action(connection, action_id)
    if existing is not None:
        if (existing['tray_id'], existing['position'], existing['body_sha256']) != (
                tray_id, page['position'], page['body_sha256']):
            raise ValueError('feed_parameters_changed')
        return existing
    if clip is not None and connection.execute(
            'SELECT 1 FROM feed_actions WHERE clip = ?', (clip,)).fetchone():
        raise ValueError('clip_in_use')
    connection.execute('''
        INSERT INTO feed_actions (action_id, tray_id, position, body, body_sha256, phase, clip)
        VALUES (?, ?, ?, ?, ?, 'fed', ?)
    ''', (action_id, tray_id, page['position'], page['body'], page['body_sha256'], clip))
    return get_feed_action(connection, action_id)


def record_press(connection, action_id, mark):
    changed = connection.execute('''
        UPDATE feed_actions SET phase = 'pressed', mark = ?
        WHERE action_id = ? AND phase = 'fed'
    ''', (mark, action_id)).rowcount
    if changed != 1:
        raise ValueError('feed_not_ready_for_press')
    return get_feed_action(connection, action_id)


def record_hold(connection, action_id):
    changed = connection.execute('''
        UPDATE feed_actions SET held_from = phase, phase = 'held'
        WHERE action_id = ? AND phase IN ('fed', 'pressed')
    ''', (action_id,)).rowcount
    if changed != 1:
        raise ValueError('feed_cannot_hold')
    return get_feed_action(connection, action_id)


def get_feed_action(connection, action_id):
    row = connection.execute('SELECT * FROM feed_actions WHERE action_id = ?', (action_id,)).fetchone()
    return dict(row) if row is not None else None


def finish_feed(connection, action_id, phase):
    if phase not in ('landed', 'unlanded'):
        raise ValueError('invalid_feed_end')
    changed = connection.execute('''
        UPDATE feed_actions SET phase = ?, held_from = NULL, mark = NULL, clip = NULL
        WHERE action_id = ? AND phase IN ('fed', 'pressed', 'held')
    ''', (phase, action_id)).rowcount
    if changed != 1:
        raise ValueError('feed_already_ended')
