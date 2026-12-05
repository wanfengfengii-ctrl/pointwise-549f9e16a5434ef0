from uuid import uuid4

from edition.jobs import get_job_page
from paper.device import LandingReplyLost, actuate_sheet
from press.orders import begin_attempt, claim_order, get_order, record_outcome
from press.recovery import reconcile_order


def submit_production(workspace, controls, job_id, position, request_id):
    return execute_print_order(workspace, controls, job_id, position, 'production', request_id)


def execute_print_order(workspace, controls, job_id, position, purpose, request_id):
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError('invalid_job_id')
    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError('invalid_request_id')
    if type(position) is not int or not 0 < position < 2**63:
        raise ValueError('invalid_position')
    if purpose not in ('proof', 'production'):
        raise ValueError('invalid_purpose')

    with workspace.open('press', write=True) as connection:
        order = get_order(connection, request_id)
        if order is not None:
            claim_order(connection, request_id, job_id, position, purpose)
        with workspace.open('edition') as edition:
            page = get_job_page(edition, job_id, position)
        if order is None:
            order = claim_order(connection, request_id, job_id, position, purpose)
        should_actuate = order['state'] in (None, 'unlanded')
        if should_actuate:
            order = begin_attempt(connection, request_id)

    if not should_actuate and order['state'] != 'landed':
        order, should_actuate = reconcile_order(workspace, order, controls)
        if order['state'] == 'unlanded':
            with workspace.open('press', write=True) as connection:
                latest = get_order(connection, request_id)
                should_actuate = latest['state'] == 'unlanded'
                order = begin_attempt(connection, request_id) if should_actuate else latest

    if should_actuate:
        action_id = order['action_id']
        try:
            outcome = actuate_sheet(workspace, controls, request_id, action_id, page,
                                    mark=f'margin-{uuid4().hex}')
        except LandingReplyLost:
            with workspace.open('press', write=True) as connection:
                record_outcome(connection, request_id, action_id,
                               {'status': 'pending', 'action_id': action_id})
            raise
        with workspace.open('press', write=True) as connection:
            order = record_outcome(connection, request_id, action_id, outcome)

    result = {name: order[name] for name in ('request_id', 'job_id', 'position', 'purpose', 'action_id')}
    if order['state'] == 'landed':
        return {**result, 'status': 'landed', 'landing_id': order['landing_id'],
                'body_sha256': page['body_sha256']}
    return {**result, 'status': 'pending'}
