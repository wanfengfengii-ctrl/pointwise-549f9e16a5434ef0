from paper.jams import clear_jam
from paper.trays import scan_tray


def handle_recover(workspace, controls, payload):
    tray_id = payload.get('tray_id')
    jam_id = payload.get('jam_id')
    if not isinstance(tray_id, str) or not tray_id.strip():
        raise ValueError('invalid_tray_id')
    if not isinstance(jam_id, str) or not jam_id.strip():
        raise ValueError('invalid_jam_id')
    observation = controls.clearance_for(jam_id)
    with workspace.open('paper', write=True) as connection:
        scene = clear_jam(connection, tray_id, jam_id, observation)
    return (202 if scene['status'] == 'pending' else 200), scene


def handle_scan(workspace, query):
    tray_id = query.get('tray_id', 'main')
    if not tray_id.strip():
        raise ValueError('invalid_tray_id')
    with workspace.open('paper') as connection:
        return 200, {'tray_id': tray_id, 'sheets': scan_tray(connection, tray_id)}
