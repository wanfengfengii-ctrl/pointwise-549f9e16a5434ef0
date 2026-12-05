from paper.impressions import read_action_result
from press.orders import record_outcome


def reconcile_order(workspace, order, controls):
    action_id = order['action_id']
    request_id = order['request_id']
    with workspace.open('paper') as connection:
        outcome = read_action_result(connection, action_id,
                                     paused=controls.query_paused(request_id))
    if outcome['status'] == 'not_started':
        return order, True
    with workspace.open('press', write=True) as connection:
        order = record_outcome(connection, request_id, action_id, outcome)
    return order, False
