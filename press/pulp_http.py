from press.pulp import pulp_sheet


def handle_pulp(workspace, payload):
    status, result = pulp_sheet(workspace, payload.get('job_id'), payload.get('sheet_id'),
                                payload.get('request_id'))
    return status, result
