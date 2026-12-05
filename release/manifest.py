def build_manifest(book_no, ready):
    pages = []
    for page in ready['pages']:
        accepted = page['accepted']
        pages.append({
            'position': page['position'],
            'body': page['body'],
            'body_sha256': page['body_sha256'],
            'receipt_id': accepted['receipt_id'],
            'source': {key: accepted[key] for key in ('sheet_id', 'request_id', 'action_id', 'landing_id')},
        })
    return {
        'status': 'issued',
        'book_no': book_no,
        'job_id': ready['job_id'],
        'edition_id': ready['edition_id'],
        'revision_id': ready['revision_id'],
        'pages': pages,
    }
