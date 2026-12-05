from tests.support import PressroomCase, report_scenario


class ReleaseTests(PressroomCase):
    def test_issue_requires_exact_missing_positions(self):
        self.publish()
        for position in (1, 3):
            _, sheet = self.print_sheet(position, f'page-{position}')
            self.accept(sheet)
        status, result = self.room.issue()
        self.assertEqual((status, result['status'], result['missing_positions']), (409, 'incomplete', [2]))
        self.assertNotIn('book_no', result)
        self.assertEqual(self.room.query_rows('binding', 'SELECT COUNT(*) FROM books'), [(0,)])
        _, sheet = self.print_sheet(2, 'page-2')
        self.accept(sheet)
        status, book = self.room.issue()
        self.assertEqual(status, 200)
        positions = [page['position'] for page in book['pages']]
        self.assertEqual(positions, [1, 2, 3])
        report_scenario('V7', {'expected_positions': [1, 2, 3], 'accepted_before': [1, 3]},
                        [2], result['missing_positions'], [1, 2, 3], positions,
                        ['binding/readiness.py', 'binding/pages.py', 'release/issue.py'],
                        '手工从三项页表划去第 1 和第 3 页，补第 2 页后核对实际签出顺序')

    def test_snapshot_reissue_and_unknown_book_after_new_edition(self):
        original = self.publish()
        receipts = {}
        for pos in (3, 1, 2):
            _, sheet = self.print_sheet(pos, f'old-{pos}')
            receipts[pos] = self.accept(sheet)
        status, original_book = self.room.issue()
        self.assertEqual(status, 200)
        self.assertEqual(original_book['edition_id'], original['edition_id'])
        self.assertEqual([page['position'] for page in original_book['pages']], [1, 2, 3])
        self.assertEqual([page['body'] for page in original_book['pages']], ['C 开门', 'A 到齐', 'B 分书'])
        self.assertEqual([page['source'] for page in original_book['pages']],
                         [receipts[pos]['source'] for pos in (1, 2, 3)])
        self.assertEqual([page['receipt_id'] for page in original_book['pages']],
                         [receipts[pos]['receipt_id'] for pos in (1, 2, 3)])

        lookup = {'book_no': original_book['book_no']}
        self.assertEqual(self.room.request('/read', **lookup), (200, original_book))
        updated_pages = ['改从东门进入', 'A 到齐', 'B 分书', '请在此领取']
        status, _ = self.room.request('/revisions', payload={
            'revision_id': 'reading-room', 'pages': updated_pages,
        })
        self.assertEqual(status, 200)
        updated = self.publish('next')
        self.assertNotEqual(updated['edition_id'], original_book['edition_id'])
        new_output, new_sheet = self.print_sheet(1, 'latest-1', job_id='next')
        self.assertEqual(new_sheet['body'], '改从东门进入')
        self.assertNotEqual(new_output['landing_id'], original_book['pages'][0]['source']['landing_id'])
        self.room.reopen()
        self.assertEqual(self.room.request('/read', **lookup), (200, original_book))
        self.assertEqual(self.room.issue(), (200, original_book))
        self.assertEqual(self.room.query_rows('binding', 'SELECT COUNT(*) FROM books'), [(1,)])
        status, unknown = self.room.request('/read', book_no='unknown')
        self.assertEqual((status, unknown.get('reason')), (404, 'unknown_book'))
