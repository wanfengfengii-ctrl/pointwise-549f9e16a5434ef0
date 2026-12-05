from binding.pages import list_accepted_pages
from edition.jobs import get_job


def check_readiness(workspace, binding_connection, job_id):
    with workspace.open('edition') as edition:
        job = get_job(edition, job_id)
    accepted = {page['position']: page for page in list_accepted_pages(binding_connection, job_id)}
    missing = [page['position'] for page in job['pages'] if page['position'] not in accepted]
    if missing:
        return {'job_id': job_id, 'status': 'incomplete', 'missing_positions': missing}
    pages = [
        {**page, 'accepted': accepted[page['position']]}
        for page in job['pages']
    ]
    return {**job, 'status': 'ready', 'pages': pages}
