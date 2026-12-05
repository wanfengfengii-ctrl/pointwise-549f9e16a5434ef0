from binding.pages import accept_page, get_accepted_page
from binding.receipts import find_receipt, save_receipt
from edition.jobs import get_job_page
from paper.trays import get_scanned_sheet, remove_sheet
from paper.wetting import get_departure, get_take_by_position, get_take_by_sheet, take_sheet
from press.orders import find_landing_by_mark


def _response(job_id, position, sheet_id, status, reason=None):
    body = {'job_id': job_id, 'position': position, 'sheet_id': sheet_id, 'status': status}
    if reason is not None:
        body['reason'] = reason
    return body


def _rejected(job_id, position, sheet_id, reason):
    return _response(job_id, position, sheet_id, 'rejected', reason)


def _pending(job_id, position, sheet_id):
    return _response(job_id, position, sheet_id, 'pending', 'print_origin_unconfirmed')


def _finish_binding(workspace, job_id, position, sheet_id, origin):
    with workspace.open('binding', write=True) as connection:
        replay = find_receipt(connection, job_id, sheet_id)
        if replay is not None:
            return replay
        accepted = get_accepted_page(connection, job_id, position)
        if accepted is not None:
            if accepted['sheet_id'] != sheet_id:
                return _rejected(job_id, position, sheet_id, 'position_occupied')
        else:
            accept_page(connection, job_id, position, sheet_id, origin)
        return save_receipt(connection, job_id, position, sheet_id)


def collect_wet(workspace, job_id, sheet_id):
    with workspace.open('paper') as paper:
        departure = get_departure(paper, sheet_id)
        sheet = get_scanned_sheet(paper, sheet_id)
        taken = get_take_by_sheet(paper, sheet_id)

    if departure is not None:
        if departure['kind'] == 'collected' and departure['job_id'] == job_id and taken is not None:
            origin = {name: taken[name] for name in ('request_id', 'action_id', 'landing_id')}
            return _finish_binding(workspace, job_id, departure['position'], sheet_id, origin)
        position = departure['position']
        reason = 'sheet_already_pulped' if departure['kind'] == 'pulped' else 'sheet_already_collected'
        return _rejected(job_id, position, sheet_id, reason)

    if sheet is None:
        raise KeyError('unknown_sheet')

    position = sheet['position']
    with workspace.open('press') as press:
        origin = find_landing_by_mark(press, sheet['mark'])
    if origin is not None and origin['purpose'] != 'production':
        return _rejected(job_id, position, sheet_id, 'proof_sheet')
    if origin is not None and (origin['job_id'], origin['position']) != (job_id, position):
        return _rejected(job_id, position, sheet_id, 'wrong_print_origin')

    with workspace.open('edition') as edition:
        page = get_job_page(edition, job_id, position)
    if sheet['body_sha256'] != page['body_sha256'] or sheet['body'] != page['body']:
        return _rejected(job_id, position, sheet_id, 'wrong_page_content')
    if origin is None:
        return _pending(job_id, position, sheet_id)

    with workspace.open('paper', write=True) as paper:
        departure = get_departure(paper, sheet_id)
        if departure is not None:
            reason = 'sheet_already_pulped' if departure['kind'] == 'pulped' else 'sheet_already_collected'
            return _rejected(job_id, position, sheet_id, reason)
        existing = get_take_by_position(paper, job_id, position)
        if existing is not None:
            return _rejected(job_id, position, sheet_id, 'position_occupied')
        take_sheet(paper, sheet, job_id, origin)
        remove_sheet(paper, sheet_id)

    return _finish_binding(workspace, job_id, position, sheet_id, origin)
