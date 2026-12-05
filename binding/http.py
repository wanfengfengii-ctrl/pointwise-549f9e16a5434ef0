from binding.intake import collect_sheet


def handle_collect(workspace, payload):
    result = collect_sheet(workspace, payload.get('job_id'), payload.get('sheet_id'))
    status = {'accepted': 200, 'pending': 202, 'rejected': 409}
    return status[result['status']], result
