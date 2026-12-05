import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from binding.pages import initialize_pages
from binding.receipts import initialize_receipts
from edition.jobs import initialize_jobs
from edition.revisions import get_revision, initialize_revisions, save_revision
from paper.feed import initialize_feed
from paper.impressions import initialize_impressions
from paper.jams import initialize_jams
from paper.trays import initialize_trays
from paper.wetting import initialize_wetting
from press.orders import initialize_orders
from release.records import initialize_books


class Workspace:
    def __init__(self, directory):
        self.directory = Path(directory)

    @contextmanager
    def open(self, owner, *, write=False):
        if owner not in ('edition', 'press', 'paper', 'binding'):
            raise ValueError('unknown_state_owner')
        connection = sqlite3.connect(self.directory / f'{owner}.sqlite3', timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute('PRAGMA foreign_keys = ON')
            with connection:
                connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
                yield connection
        finally:
            connection.close()


def load_sample_drafts(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS bootstrap_runs (name TEXT PRIMARY KEY) WITHOUT ROWID
    ''')
    loaded = connection.execute(
        'SELECT 1 FROM bootstrap_runs WHERE name = ?', ('sample_drafts_v1',)
    ).fetchone()
    if loaded is not None:
        return
    source = Path(__file__).resolve().parents[1] / 'samples' / 'drafts.json'
    drafts = json.loads(source.read_text(encoding='utf-8'))['drafts']
    for draft in drafts:
        revision_id = draft['revision_id']
        try:
            get_revision(connection, revision_id)
        except KeyError:
            save_revision(connection, revision_id, draft['pages'])
    connection.execute('INSERT INTO bootstrap_runs VALUES (?)', ('sample_drafts_v1',))


def initialize_workspace(directory):
    workspace = Workspace(directory)
    workspace.directory.mkdir(parents=True, exist_ok=True)
    with workspace.open('edition', write=True) as connection:
        initialize_revisions(connection)
        initialize_jobs(connection)
        load_sample_drafts(connection)
    with workspace.open('press', write=True) as connection:
        initialize_orders(connection)
    with workspace.open('paper', write=True) as connection:
        initialize_feed(connection)
        initialize_trays(connection)
        initialize_impressions(connection)
        initialize_jams(connection)
        initialize_wetting(connection)
    with workspace.open('binding', write=True) as connection:
        initialize_pages(connection)
        initialize_receipts(connection)
        initialize_books(connection)
    return workspace
