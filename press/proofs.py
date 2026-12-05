from press.production import execute_print_order


def submit_proof(workspace, controls, job_id, position, request_id):
    return execute_print_order(workspace, controls, job_id, position, 'proof', request_id)
