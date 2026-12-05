from press.production import submit_production
from press.proofs import submit_proof


def handle_print(workspace, controls, payload):
    purpose = payload.get('purpose')
    if purpose == 'proof':
        submit = submit_proof
    elif purpose == 'production':
        submit = submit_production
    else:
        raise ValueError('invalid_purpose')
    result = submit(workspace, controls, payload.get('job_id'), payload.get('position'),
                    payload.get('request_id'))
    return (200 if result['status'] == 'landed' else 202), result
