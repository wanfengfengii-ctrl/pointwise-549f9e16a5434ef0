from http.client import RemoteDisconnected

from tests.support import PressroomCase


class BindingTests(PressroomCase):
    def test_same_sheet_replays_one_receipt_after_reopen(self):
        self.publish()
        result, sheet = self.print_sheet(2, 'page-2')
        receipt = self.accept(sheet)
        self.assertEqual(receipt['position'], 2)
        self.assertEqual(receipt['source'], {
            'sheet_id': sheet['sheet_id'], 'request_id': 'page-2',
            'action_id': result['action_id'], 'landing_id': result['landing_id'],
        })
        self.room.reopen()
        self.room.controls.pause_query('page-2')
        self.assertEqual(self.room.collect(sheet), (200, receipt))
        self.assertEqual(self.room.query_rows('binding', 'SELECT receipt_id FROM binding_receipts'),
                         [(receipt['receipt_id'],)])
        self.assertEqual(self.room.query_rows('binding', 'SELECT position, sheet_id FROM accepted_pages'),
                         [(2, sheet['sheet_id'])])

    def test_occupied_position_and_foreign_job_preserve_real_origin(self):
        self.publish()
        self.publish('foreign')
        _, original = self.print_sheet(2, 'first')
        original_receipt = self.accept(original)
        _, other = self.print_sheet(2, 'spare')
        status, outcome = self.room.collect(other)
        self.assertEqual((status, outcome.get('reason')), (409, 'position_occupied'))
        _, foreign = self.print_sheet(2, 'far', job_id='foreign')
        status, outcome = self.room.collect(foreign)
        self.assertEqual((status, outcome.get('reason')), (409, 'wrong_print_origin'))
        self.assertEqual(self.room.collect(original), (200, original_receipt))
        self.assertEqual(self.room.query_rows('binding', 'SELECT sheet_id FROM accepted_pages'),
                         [(original['sheet_id'],)])

    def test_pending_isolation_and_same_text_proof_rejected(self):
        self.publish()
        _, first = self.print_sheet(1, 'one')
        first_receipt = self.accept(first)
        _, trial = self.print_sheet(2, 'trial', purpose='proof')
        _, third = self.print_sheet(3, 'three')
        self.room.controls.configure('two', drop_reply=True)
        self.room.controls.pause_query('two')
        before = self.room.sheets()
        with self.assertRaises(RemoteDisconnected):
            self.room.print_page(2, 'two')
        official = self.room.only_new_sheet(before)
        self.assertEqual(trial['body_sha256'], official['body_sha256'])
        status, rejected = self.room.collect(trial)
        self.assertEqual((status, rejected.get('reason')), (409, 'proof_sheet'))
        self.assertNotIn('receipt_id', rejected)
        status, held = self.room.collect(official)
        self.assertEqual((status, held['status']), (202, 'pending'))
        self.assertNotIn('receipt_id', held)
        self.assertEqual(self.room.print_page(2, 'two')[0], 202)
        third_receipt = self.accept(third)
        self.assertEqual(third_receipt['position'], 3)
        self.assertEqual(self.room.collect(first), (200, first_receipt))
        self.assertEqual(self.room.issue(), (409, {
            'job_id': 'batch', 'status': 'incomplete', 'missing_positions': [2],
        }))
        self.assertEqual(self.room.query_rows('binding', 'SELECT position FROM binding_receipts ORDER BY position'),
                         [(1,), (3,)])
