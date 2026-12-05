import json
import sqlite3
import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

from paper.device import PaperControls
from release.http import make_server


class Room:
    def __init__(self, directory):
        self.directory = directory
        self.controls = PaperControls()
        self.server = None
        self.thread = None
        self.opener = build_opener(ProxyHandler({}))

    def start(self):
        self.server = make_server(self.directory, controls=self.controls)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                raise RuntimeError('HTTP server thread did not stop')
            self.server = None
            self.thread = None

    def reopen(self):
        self.stop()
        self.start()

    def request(self, path, *, payload=None, **query):
        host, port = self.server.server_address
        url = f'http://{host}:{port}{path}'
        if query:
            url += '?' + urlencode(query)
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        request = Request(url, data=data, headers={'Content-Type': 'application/json'})
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.loads(response.read())

    def publish(self, job_id='batch', pages=None):
        if pages is None:
            status, revision = self.request('/revisions', revision_id='reading-room')
            if status != 200:
                raise AssertionError((status, revision))
            pages = revision['pages']
        return self.request('/publish', payload={'job_id': job_id, 'revision_id': 'reading-room',
                                                 'pages': pages})

    def print_page(self, position, request_id, *, purpose='production', job_id='batch'):
        return self.request('/print', payload={'job_id': job_id, 'position': position,
                                                'purpose': purpose, 'request_id': request_id})

    def sheets(self):
        status, data = self.request('/tray')
        if status != 200:
            raise AssertionError((status, data))
        return data['sheets']

    def only_new_sheet(self, before):
        known = {sheet['sheet_id'] for sheet in before}
        new = [sheet for sheet in self.sheets() if sheet['sheet_id'] not in known]
        if len(new) != 1:
            raise AssertionError(('expected one newly landed sheet', new))
        return new[0]

    def collect(self, sheet, job_id='batch'):
        return self.request('/collect', payload={'job_id': job_id, 'sheet_id': sheet['sheet_id']})

    def issue(self, job_id='batch'):
        return self.request('/issue', payload={'job_id': job_id})

    def recover(self, jam_id, tray_id='main'):
        return self.request('/recover', payload={'jam_id': jam_id, 'tray_id': tray_id})

    def query_rows(self, owner, sql, parameters=()):
        path = self.directory / f'{owner}.sqlite3'
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as connection:
            return connection.execute(sql, parameters).fetchall()

    def landing_count(self):
        return self.query_rows('paper', "SELECT COUNT(*) FROM action_results WHERE status = 'landed'")[0][0]

    def jam_for(self, request_id):
        actions = self.query_rows('press', '''
            SELECT action_id FROM press_attempts WHERE request_id = ? ORDER BY number DESC LIMIT 1
        ''', (request_id,))
        if len(actions) != 1:
            raise AssertionError(('expected a print action', actions))
        jams = self.query_rows('paper', 'SELECT jam_id FROM paper_jams WHERE action_id = ?', actions[0])
        if len(jams) != 1:
            raise AssertionError(('expected a jam', jams))
        return jams[0][0]


class PressroomCase(unittest.TestCase):
    def setUp(self):
        from pathlib import Path

        directory = self.enterContext(TemporaryDirectory())
        self.room = Room(Path(directory))
        self.addCleanup(self.room.stop)
        self.room.start()

    def publish(self, job_id='batch', pages=None):
        status, job = self.room.publish(job_id, pages)
        self.assertEqual(status, 201, job)
        return job

    def print_sheet(self, position, request_id, *, purpose='production', job_id='batch'):
        before = self.room.sheets()
        status, result = self.room.print_page(position, request_id, purpose=purpose, job_id=job_id)
        self.assertEqual(status, 200, result)
        self.assertEqual(result['status'], 'landed')
        return result, self.room.only_new_sheet(before)

    def accept(self, sheet, job_id='batch'):
        status, receipt = self.room.collect(sheet, job_id)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt['status'], 'accepted')
        return receipt


def report_scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual,
                    code_paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id,
        'input': inputs,
        'expected': expected,
        'actual': actual,
        'downstream_expected': downstream_expected,
        'downstream_actual': downstream_actual,
        'code_paths': code_paths,
        'oracle': oracle,
    }, ensure_ascii=False), flush=True)


def demo():
    from pathlib import Path

    with TemporaryDirectory() as directory:
        room = Room(Path(directory))
        room.start()
        try:
            pages = ['C 开门', 'A 到齐', 'B 分书']
            status, job = room.publish('demo', pages)
            if status != 201:
                raise AssertionError(job)
            before = room.sheets()
            status, proof = room.print_page(2, 'demo-proof', purpose='proof', job_id='demo')
            if status != 200 or proof['purpose'] != 'proof':
                raise AssertionError(proof)
            proof_sheet = room.only_new_sheet(before)
            status, rejected = room.collect(proof_sheet, 'demo')
            if proof_sheet['body'] != 'A 到齐' or (status, rejected.get('reason')) != (409, 'proof_sheet'):
                raise AssertionError((proof_sheet, rejected))

            expected_origins = {}
            for position in (3, 1, 2):
                before = room.sheets()
                status, result = room.print_page(position, f'demo-{position}', job_id='demo')
                if status != 200 or result['status'] != 'landed':
                    raise AssertionError(result)
                sheet = room.only_new_sheet(before)
                expected_origins[position] = {
                    'sheet_id': sheet['sheet_id'], 'request_id': f'demo-{position}',
                    'action_id': result['action_id'], 'landing_id': result['landing_id'],
                }
                status, receipt = room.collect(sheet, 'demo')
                if status != 200 or receipt['source'] != expected_origins[position]:
                    raise AssertionError(receipt)
            status, book = room.issue('demo')
            if status != 200:
                raise AssertionError(book)
            actual = [(page['position'], page['body']) for page in book['pages']]
            expected = [(1, 'C 开门'), (2, 'A 到齐'), (3, 'B 分书')]
            origins = [page['source'] for page in book['pages']]
            expected_sources = [expected_origins[position] for position in (1, 2, 3)]
            room.reopen()
            read_status, read_back = room.request('/read', book_no=book['book_no'])
            if actual != expected or origins != expected_sources or read_status != 200 or read_back != book:
                raise AssertionError((book, read_back))
            print(json.dumps(book, ensure_ascii=False))
        finally:
            room.stop()


if __name__ == '__main__':
    demo()
