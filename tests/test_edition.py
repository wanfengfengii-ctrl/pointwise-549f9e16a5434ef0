from tests.support import PressroomCase, report_scenario


class EditionTests(PressroomCase):
    def test_bootstrap_preserves_edit(self):
        original = self.publish()
        edited = ['C 开门', '请从东门进入', 'B 分书']
        status, result = self.room.request('/revisions', payload={
            'revision_id': 'reading-room', 'pages': edited,
        })
        self.assertEqual(status, 200, result)
        self.room.reopen()
        self.room.reopen()
        self.assertEqual(self.room.request('/revisions', revision_id='reading-room'),
                         (200, {'revision_id': 'reading-room', 'pages': edited}))
        status, old_job = self.room.request('/jobs', job_id='batch')
        self.assertEqual(status, 200)
        self.assertEqual(old_job['edition_id'], original['edition_id'])
        self.assertEqual(old_job['pages'], original['pages'])
        new_job = self.publish('new-batch')
        self.assertNotEqual(new_job['edition_id'], original['edition_id'])
        _, proof = self.print_sheet(2, 'edited-proof', purpose='proof', job_id='new-batch')
        self.assertEqual(proof['body'], '请从东门进入')

    def test_page_order_and_proof_output(self):
        pages = ['C 开门', 'A 到齐', 'B 分书']
        job = self.publish(pages=pages)
        expected = [[1, 'C 开门'], [2, 'A 到齐'], [3, 'B 分书']]
        actual = [[page['position'], page['body']] for page in job['pages']]
        self.assertEqual(actual, expected)
        outcome, sheet = self.print_sheet(2, 'sample', purpose='proof')
        self.assertEqual(outcome['purpose'], 'proof')
        self.assertEqual(self.room.landing_count(), 1)
        self.assertEqual((sheet['position'], sheet['body']), (2, 'A 到齐'))
        downstream = {'position': sheet['position'], 'body': sheet['body'], 'purpose': outcome['purpose']}
        report_scenario('V1.page_order', pages, expected, actual,
                        {'position': 2, 'body': 'A 到齐', 'purpose': 'proof'}, downstream,
                        ['edition/layout.py', 'edition/jobs.py', 'press/proofs.py', 'paper/trays.py'],
                        '按提交的三项手工标页，再检查真实落盘的第 2 页试印')

    def test_duplicate_and_blank_pages_keep_their_positions(self):
        job = self.publish(pages=['同文', '', '同文'])
        self.assertEqual([(page['position'], page['body']) for page in job['pages']],
                         [(1, '同文'), (2, ''), (3, '同文')])
        _, sheet = self.print_sheet(2, 'blank-proof', purpose='proof')
        self.assertEqual(sheet['body'], '')

    def test_empty_and_invalid_manuscripts_leave_no_job(self):
        self.publish()
        before = self.room.request('/jobs')
        for key, fields, reason in (
            ('empty', {'pages': []}, 'empty_manuscript'),
            ('missing-pages', {}, 'pages_must_be_an_array'),
            ('numbers', {'pages': ['文字', 3]}, 'page_must_be_text'),
        ):
            with self.subTest(key=key):
                status, body = self.room.request('/publish', payload={
                    'job_id': key, 'revision_id': 'reading-room', **fields,
                })
                self.assertEqual((status, body.get('reason')), (400, reason))
        self.room.reopen()
        self.assertEqual(self.room.request('/jobs'), before)
        self.assertEqual(self.room.query_rows('edition', 'SELECT COUNT(*) FROM editions'), [(1,)])

    def test_missing_revision_leaves_no_job(self):
        status, result = self.room.request('/publish', payload={
            'job_id': 'never-made', 'revision_id': 'absent', 'pages': ['有效正文'],
        })
        self.assertEqual((status, result.get('reason')), (404, 'missing_revision'))
        self.room.reopen()
        self.assertEqual(self.room.request('/jobs'), (200, {'job_ids': []}))
        self.assertEqual(self.room.request('/jobs', job_id='never-made')[0], 404)
