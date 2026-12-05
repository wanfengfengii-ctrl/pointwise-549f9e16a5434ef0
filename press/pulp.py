from edition.jobs import get_job_page, is_pulpable
from paper.trays import get_scanned_sheet, remove_sheet
from paper.wetting import (
    get_departure, get_pulp, pulp_result, record_pulp,
)
from press.orders import RequestConflict, find_landing_by_mark


def pulp_sheet(workspace, job_id, sheet_id, request_id):
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError('invalid_job_id')
    if not isinstance(sheet_id, str) or not sheet_id.strip():
        raise ValueError('invalid_sheet_id')
    if not isinstance(request_id, str) or not request_id.strip():
        raise ValueError('invalid_request_id')

    with workspace.open('paper') as paper:
        prior = get_pulp(paper, request_id)
    if prior is not None:
        if (prior['job_id'], prior['sheet_id']) != (job_id, sheet_id):
            raise RequestConflict('pulp_request_parameters_changed')
        return 200, pulp_result(prior)

    with workspace.open('edition') as edition:
        pulpable = is_pulpable(edition, job_id)

    with workspace.open('paper') as paper:
        departure = get_departure(paper, sheet_id)
        sheet = get_scanned_sheet(paper, sheet_id)

    if departure is not None:
        reason = 'sheet_already_pulped' if departure['kind'] == 'pulped' else 'sheet_already_collected'
        return 409, {'status': 'rejected', 'reason': reason, 'job_id': job_id,
                     'position': departure['position'], 'sheet_id': sheet_id}

    if sheet is None:
        raise KeyError('unknown_sheet')

    position = sheet['position']
    response = {'job_id': job_id, 'position': position, 'sheet_id': sheet_id}

    if not pulpable:
        return 409, {**response, 'status': 'rejected', 'reason': 'job_not_pulpable'}

    with workspace.open('press') as press:
        origin = find_landing_by_mark(press, sheet['mark'])

    if origin is not None and origin['purpose'] != 'production':
        return 409, {**response, 'status': 'rejected', 'reason': 'proof_sheet'}
    if origin is not None and (origin['job_id'], origin['position']) != (job_id, position):
        return 409, {**response, 'status': 'rejected', 'reason': 'wrong_print_origin'}

    with workspace.open('edition') as edition:
        page = get_job_page(edition, job_id, position)
    if sheet['body_sha256'] != page['body_sha256'] or sheet['body'] != page['body']:
        return 409, {**response, 'status': 'rejected', 'reason': 'wrong_page_content'}
    if origin is None:
        return 202, {**response, 'status': 'pending', 'reason': 'print_origin_unconfirmed'}

    with workspace.open('paper', write=True) as paper:
        prior = get_pulp(paper, request_id)
        if prior is not None:
            if (prior['job_id'], prior['sheet_id']) != (job_id, sheet_id):
                raise RequestConflict('pulp_request_parameters_changed')
            return 200, pulp_result(prior)
        departure = get_departure(paper, sheet_id)
        if departure is not None:
            reason = 'sheet_already_pulped' if departure['kind'] == 'pulped' else 'sheet_already_collected'
            return 409, {**response, 'status': 'rejected', 'reason': reason}
        current = get_scanned_sheet(paper, sheet_id)
        if current is None:
            raise KeyError('unknown_sheet')
        record = record_pulp(paper, request_id, job_id, current, origin)
        remove_sheet(paper, sheet_id)

    return 200, pulp_result(record)

