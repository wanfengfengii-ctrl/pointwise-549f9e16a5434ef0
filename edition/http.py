from edition.jobs import get_job, list_job_ids, publish_job
from edition.revisions import get_revision, save_revision


def handle_publish(workspace, payload):
    with workspace.open('edition', write=True) as connection:
        job = publish_job(connection, payload.get('job_id'), payload.get('revision_id'),
                          payload.get('pages'), payload.get('pulpable'))
    return 201, {'status': 'published', **job}


def handle_save_revision(workspace, payload):
    with workspace.open('edition', write=True) as connection:
        revision = save_revision(connection, payload.get('revision_id'), payload.get('pages'))
    return 200, {'status': 'saved', **revision}


def handle_read_revision(workspace, query):
    revision_id = query.get('revision_id')
    if not revision_id or not revision_id.strip():
        raise ValueError('invalid_revision_id')
    with workspace.open('edition') as connection:
        return 200, get_revision(connection, revision_id)


def handle_read_jobs(workspace, query):
    with workspace.open('edition') as connection:
        if 'job_id' in query:
            return 200, get_job(connection, query['job_id'])
        return 200, {'job_ids': list_job_ids(connection)}
