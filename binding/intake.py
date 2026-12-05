from binding.pages import accept_page, get_accepted_page
from binding.receipts import find_receipt, save_receipt
from binding.wet import collect_wet
from edition.jobs import get_job_page, is_pulpable
from paper.trays import get_scanned_sheet
from press.orders import find_landing_by_mark


def collect_sheet(workspace, job_id, sheet_id):
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError('invalid_job_id')
    if not isinstance(sheet_id, str) or not sheet_id.strip():
        raise ValueError('invalid_sheet_id')
    with workspace.open('edition') as edition:
        wet_mode = is_pulpable(edition, job_id)
    if wet_mode:
        return collect_wet(workspace, job_id, sheet_id)

    with workspace.open('binding', write=True) as connection:
        replay = find_receipt(connection, job_id, sheet_id)
        if replay is not None:
            return replay
        with workspace.open('paper') as paper:
            sheet = get_scanned_sheet(paper, sheet_id)
        if sheet is None:
            raise KeyError('unknown_sheet')

        position = sheet['position']
        response = {'job_id': job_id, 'position': position, 'sheet_id': sheet_id}
        with workspace.open('press') as press:
            origin = find_landing_by_mark(press, sheet['mark'])
        if origin is not None and origin['purpose'] != 'production':
            return {**response, 'status': 'rejected', 'reason': 'proof_sheet'}
        if origin is not None and (origin['job_id'], origin['position']) != (job_id, position):
            return {**response, 'status': 'rejected', 'reason': 'wrong_print_origin'}

        with workspace.open('edition') as edition:
            page = get_job_page(edition, job_id, position)
        if sheet['body_sha256'] != page['body_sha256'] or sheet['body'] != page['body']:
            return {**response, 'status': 'rejected', 'reason': 'wrong_page_content'}
        if origin is None:
            return {**response, 'status': 'pending', 'reason': 'print_origin_unconfirmed'}
        if get_accepted_page(connection, job_id, position) is not None:
            return {**response, 'status': 'rejected', 'reason': 'position_occupied'}
        accept_page(connection, job_id, position, sheet_id, origin)
        return save_receipt(connection, job_id, position, sheet_id)
