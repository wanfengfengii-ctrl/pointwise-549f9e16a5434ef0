from uuid import uuid4

from paper.feed import finish_feed, get_feed_action
from paper.trays import register_landed_sheet


def initialize_impressions(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS action_results (
            action_id TEXT PRIMARY KEY REFERENCES feed_actions(action_id),
            status TEXT NOT NULL CHECK (status IN ('landed', 'unlanded')),
            landing_id TEXT UNIQUE,
            mark TEXT UNIQUE,
            CHECK ((status = 'landed') = (landing_id IS NOT NULL)),
            CHECK (status = 'landed' OR mark IS NULL)
        ) WITHOUT ROWID
    ''')


def record_landing(connection, action_id):
    outcome = read_action_result(connection, action_id)
    if outcome['status'] == 'landed':
        return outcome
    if outcome['status'] == 'unlanded':
        raise ValueError('terminated_action_cannot_land')
    feed = get_feed_action(connection, action_id)
    if feed is None or (feed['phase'] != 'pressed' and feed['held_from'] != 'pressed'):
        raise ValueError('paper_has_not_been_pressed')
    register_landed_sheet(connection, feed)
    landing_id = f'landing-{uuid4().hex}'
    connection.execute('''
        INSERT INTO action_results (action_id, status, landing_id, mark)
        VALUES (?, 'landed', ?, ?)
    ''', (action_id, landing_id, feed['mark']))
    finish_feed(connection, action_id, 'landed')
    return read_action_result(connection, action_id)


def record_unlanded_end(connection, action_id):
    outcome = read_action_result(connection, action_id)
    if outcome['status'] == 'unlanded':
        return outcome
    if outcome['status'] in ('landed', 'not_started'):
        raise ValueError('action_cannot_end_unlanded')
    connection.execute('''
        INSERT INTO action_results (action_id, status) VALUES (?, 'unlanded')
    ''', (action_id,))
    finish_feed(connection, action_id, 'unlanded')
    return read_action_result(connection, action_id)


def read_action_result(connection, action_id, *, paused=False):
    if paused:
        return {'action_id': action_id, 'status': 'pending'}
    row = connection.execute('''
        SELECT action_id, status, landing_id, mark FROM action_results WHERE action_id = ?
    ''', (action_id,)).fetchone()
    if row is not None:
        return dict(row)
    phase = get_feed_action(connection, action_id)
    return {'action_id': action_id, 'status': 'pending' if phase else 'not_started'}
