from binding.readiness import check_readiness
from release.manifest import build_manifest
from release.records import get_book_by_job, store_book


def issue_book(workspace, job_id):
    if not isinstance(job_id, str) or not job_id.strip():
        raise ValueError('invalid_job_id')
    with workspace.open('binding', write=True) as connection:
        existing = get_book_by_job(connection, job_id)
        if existing is not None:
            return existing
        ready = check_readiness(workspace, connection, job_id)
        if ready['status'] == 'incomplete':
            return ready
        manifest = build_manifest(f'book-{job_id}', ready)
        return store_book(connection, manifest)
