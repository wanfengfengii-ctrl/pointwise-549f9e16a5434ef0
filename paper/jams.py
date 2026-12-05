from uuid import uuid4

from paper.feed import get_feed_action, record_hold
from paper.impressions import record_landing, record_unlanded_end
from paper.trays import reorder_tray, scan_tray


def initialize_jams(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS paper_jams (
            jam_id TEXT PRIMARY KEY,
            action_id TEXT NOT NULL UNIQUE REFERENCES feed_actions(action_id),
            tray_id TEXT NOT NULL,
            disposition TEXT CHECK (disposition IN ('shuffle', 'land', 'discard'))
        ) WITHOUT ROWID
    ''')
    connection.execute('''
        CREATE UNIQUE INDEX IF NOT EXISTS one_open_jam_per_tray
        ON paper_jams (tray_id) WHERE disposition IS NULL
    ''')


def open_jam(connection, action_id):
    feed = get_feed_action(connection, action_id)
    if feed is None:
        raise KeyError('unknown_feed_action')
    existing = connection.execute('SELECT jam_id FROM paper_jams WHERE action_id = ?',
                                  (action_id,)).fetchone()
    if existing is not None:
        return existing['jam_id']
    if feed['phase'] in ('fed', 'pressed'):
        record_hold(connection, action_id)
    elif feed['phase'] != 'landed':
        raise ValueError('feed_cannot_jam')
    jam_id = f'jam-{uuid4().hex}'
    connection.execute('INSERT INTO paper_jams VALUES (?, ?, ?, NULL)',
                       (jam_id, action_id, feed['tray_id']))
    return jam_id


def has_open_jam(connection, tray_id):
    return connection.execute('''
        SELECT 1 FROM paper_jams WHERE tray_id = ? AND disposition IS NULL
    ''', (tray_id,)).fetchone() is not None


def clear_jam(connection, tray_id, jam_id, observation):
    jam = connection.execute('SELECT * FROM paper_jams WHERE jam_id = ? AND tray_id = ?',
                             (jam_id, tray_id)).fetchone()
    if jam is None:
        raise KeyError('unknown_jam')
    response = {'jam_id': jam_id, 'tray_id': tray_id}
    disposition = jam['disposition']
    if disposition is not None:
        return {**response, 'status': 'cleared', 'disposition': disposition,
                'sheets': scan_tray(connection, tray_id)}
    if observation is None:
        return {**response, 'status': 'pending', 'sheets': scan_tray(connection, tray_id)}

    disposition, movement = observation
    feed = get_feed_action(connection, jam['action_id'])
    if feed['phase'] == 'landed':
        if disposition != 'shuffle':
            raise ValueError('landed_sheet_can_only_be_moved')
    elif disposition == 'land':
        record_landing(connection, jam['action_id'])
    elif disposition == 'discard':
        record_unlanded_end(connection, jam['action_id'])
    else:
        raise ValueError('held_sheet_needs_an_end_result')
    sheets = reorder_tray(connection, tray_id, movement)
    connection.execute('UPDATE paper_jams SET disposition = ? WHERE jam_id = ?',
                       (disposition, jam_id))
    return {**response, 'status': 'cleared', 'disposition': disposition, 'sheets': sheets}
