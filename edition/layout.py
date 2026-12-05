from hashlib import sha256


def assign_page_positions(pages):
    if not isinstance(pages, list):
        raise ValueError('pages_must_be_an_array')
    if not pages:
        raise ValueError('empty_manuscript')
    positions = []
    for position, body in enumerate(pages, start=1):
        if not isinstance(body, str):
            raise ValueError('page_must_be_text')
        positions.append({
            'position': position,
            'body': body,
            'body_sha256': sha256(body.encode('utf-8')).hexdigest(),
        })
    return positions
