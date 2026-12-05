import unittest
from http.client import RemoteDisconnected
from pathlib import Path
from tempfile import TemporaryDirectory

from pulp_lab import LabRoom, WriteGate, seed_twins


class WetPaperCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.room = LabRoom(Path(directory))
        self.addCleanup(self.room.stop)
        self.room.start()

    def pulp(self, sheet, request_id, job_id='J'):
        return self.room.request('/pulp', payload={
            'job_id': job_id, 'sheet_id': sheet['sheet_id'], 'request_id': request_id,
        })

    def collect(self, sheet, job_id='J'):
        return self.room.collect(sheet, job_id)

    def seed(self):
        return seed_twins(self.room, pulpable=True)


class WetPulpBeforeTakeTests(WetPaperCase):
    def test_pulp_first_then_late_collect_and_spare_continues(self):
        twins = self.seed()
        first, first_origin = twins['S']
        spare, spare_origin = twins['T']

        status, pulped = self.pulp(first, 'wet-1')
        self.assertEqual(status, 200, pulped)
        self.assertEqual(pulped, {
            'status': 'pulped', 'request_id': 'wet-1', 'job_id': 'J', 'position': 1,
            'source': first_origin,
        })
        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()],
                         [spare['sheet_id']])
        self.assertEqual(self.pulp(first, 'wet-1'), (200, pulped))

        status, late = self.collect(first)
        self.assertEqual(status, 409, late)
        self.assertNotIn('receipt_id', late)

        status, receipt = self.collect(spare)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt['status'], 'accepted')
        self.assertEqual(receipt['source'], spare_origin)

        status, book = self.room.issue('J')
        self.assertEqual(status, 200, book)
        self.assertEqual(book['pages'][0]['source'], spare_origin)
        self.assertEqual(book['pages'][0]['receipt_id'], receipt['receipt_id'])

        changed = self.room.request('/pulp', payload={
            'job_id': 'J', 'sheet_id': spare['sheet_id'], 'request_id': 'wet-1',
        })
        self.assertEqual((changed[0], changed[1].get('reason')), (409, 'pulp_request_parameters_changed'))


class WetTakeLostBindingTests(WetPaperCase):
    def test_taken_page_occupied_until_same_sheet_accepted(self):
        twins = self.seed()
        first, first_origin = twins['S']
        spare, spare_origin = twins['T']

        gate = WriteGate('binding', 'before', disconnect=True)
        self.room.gate = gate
        try:
            with self.assertRaises(RemoteDisconnected):
                self.collect(first)
            self.assertTrue(gate.reached.is_set())
        finally:
            self.room.gate = None
        self.room.reopen()

        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()],
                         [spare['sheet_id']])

        status, pulped = self.pulp(first, 'wet-2')
        self.assertEqual(status, 409, pulped)

        status, blocked = self.collect(spare)
        self.assertEqual((status, blocked.get('reason')), (409, 'position_occupied'))
        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()],
                         [spare['sheet_id']])

        self.room.binding_unavailable.set()
        status, spare_pulp = self.pulp(spare, 'wet-spare')
        self.assertEqual(status, 200, spare_pulp)
        self.assertEqual(spare_pulp['source'], spare_origin)
        self.assertEqual(self.room.sheets(), [])
        self.room.binding_unavailable.clear()

        self.assertEqual(self.room.issue('J'), (409, {
            'job_id': 'J', 'status': 'incomplete', 'missing_positions': [1],
        }))

        status, receipt = self.collect(first)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt['source'], first_origin)
        self.assertEqual(self.collect(first), (200, receipt))

        status, book = self.room.issue('J')
        self.assertEqual(status, 200, book)
        self.assertEqual(book['pages'][0]['source'], first_origin)

        status, too_late = self.pulp(first, 'wet-3')
        self.assertEqual(status, 409, too_late)

    def test_binding_commit_lost_then_replay_and_tray_once(self):
        twins = self.seed()
        first, first_origin = twins['S']
        spare, spare_origin = twins['T']

        gate = WriteGate('binding', 'after', disconnect=True)
        self.room.gate = gate
        try:
            with self.assertRaises(RemoteDisconnected):
                self.collect(first)
            self.assertTrue(gate.reached.is_set())
        finally:
            self.room.gate = None
        self.room.reopen()

        status, receipt = self.collect(first)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(receipt['source'], first_origin)
        self.assertEqual(self.collect(first), (200, receipt))

        status, pulped = self.pulp(first, 'wet-4')
        self.assertEqual(status, 409, pulped)

        status, spare_blocked = self.collect(spare)
        self.assertEqual((status, spare_blocked.get('reason')), (409, 'position_occupied'))
        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()], [spare['sheet_id']])

        status, book = self.room.issue('J')
        self.assertEqual(status, 200, book)
        self.assertEqual(book['pages'][0]['source'], first_origin)


class WetPulpWithoutBindingTests(WetPaperCase):
    def test_pulp_tray_while_binding_unavailable_and_replay(self):
        twins = self.seed()
        first, _ = twins['S']
        spare, spare_origin = twins['T']
        self.assertEqual(self.collect(first)[0], 200)

        self.room.binding_unavailable.set()
        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()],
                         [spare['sheet_id']])
        status, pulped = self.pulp(spare, 'wet-9')
        self.assertEqual(status, 200, pulped)
        self.assertEqual(pulped['source'], spare_origin)
        self.assertEqual(self.room.sheets(), [])

        self.room.binding_unavailable.clear()
        self.room.reopen()
        self.assertEqual(self.pulp(spare, 'wet-9'), (200, pulped))

        changed = self.room.request('/pulp', payload={
            'job_id': 'J', 'sheet_id': first['sheet_id'], 'request_id': 'wet-9',
        })
        self.assertEqual((changed[0], changed[1].get('reason')), (409, 'pulp_request_parameters_changed'))

        status, original = self.room.print_page(1, 'J-T', job_id='J')
        self.assertEqual((status, original['status']), (200, 'landed'))
        self.assertEqual(original['landing_id'], spare_origin['landing_id'])

    def test_binding_unavailable_still_allows_pulp_of_untaken_sheet(self):
        twins = self.seed()
        first, first_origin = twins['S']
        self.room.binding_unavailable.set()
        status, pulped = self.pulp(first, 'wet-11')
        self.assertEqual(status, 200, pulped)
        self.assertEqual(pulped['source'], first_origin)

    def test_pulp_lost_reply_replays_after_reopen(self):
        twins = self.seed()
        first, first_origin = twins['S']
        spare, _ = twins['T']
        gate = WriteGate('paper', 'after', disconnect=True)
        self.room.gate = gate
        try:
            with self.assertRaises(RemoteDisconnected):
                self.pulp(first, 'wet-21')
            self.assertTrue(gate.reached.is_set())
        finally:
            self.room.gate = None
        self.room.reopen()
        status, pulped = self.pulp(first, 'wet-21')
        self.assertEqual(status, 200, pulped)
        self.assertEqual(pulped['source'], first_origin)
        self.assertEqual([sheet['sheet_id'] for sheet in self.room.sheets()],
                         [spare['sheet_id']])
        status, other = self.pulp(first, 'wet-22')
        self.assertEqual(status, 409, other)


class WetRulesTests(WetPaperCase):
    def test_pending_origin_returns_202_and_no_receipt(self):
        # Re-seed an order with an unconfirmed landing under a pulpable job.
        status, job = self.room.request('/publish', payload={
            'job_id': 'P', 'revision_id': 'reading-room', 'pages': ['甲'], 'pulpable': True,
        })
        self.assertEqual(status, 201, job)
        self.room.controls.configure('P-X', drop_reply=True)
        self.room.controls.pause_query('P-X', True)
        before = self.room.sheets()
        with self.assertRaises(RemoteDisconnected):
            self.room.print_page(1, 'P-X', job_id='P')
        sheet = self.room.only_new_sheet(before)
        status, pending = self.room.request('/pulp', payload={
            'job_id': 'P', 'sheet_id': sheet['sheet_id'], 'request_id': 'wet-p',
        })
        self.assertEqual(status, 202, pending)
        self.assertEqual(pending['status'], 'pending')
        self.assertNotIn('request_id', pending)
        self.assertEqual([item['sheet_id'] for item in self.room.sheets()],
                         [sheet['sheet_id']])
        self.room.controls.pause_query('P-X', False)
        status, landed = self.room.print_page(1, 'P-X', job_id='P')
        self.assertEqual((status, landed['status']), (200, 'landed'))
        status, pulped = self.room.request('/pulp', payload={
            'job_id': 'P', 'sheet_id': sheet['sheet_id'], 'request_id': 'wet-p',
        })
        self.assertEqual(status, 200, pulped)
        self.assertEqual(pulped['source']['landing_id'], landed['landing_id'])

    def test_proof_and_foreign_sheets_disqualified_in_both_actions(self):
        twins = self.seed()
        status, job = self.room.request('/publish', payload={
            'job_id': 'Q', 'revision_id': 'reading-room', 'pages': ['乙'], 'pulpable': True,
        })
        self.assertEqual(status, 201, job)
        before = self.room.sheets()
        status, proof = self.room.print_page(1, 'J-proof', purpose='proof', job_id='J')
        self.assertEqual(status, 200, proof)
        proof_sheet = self.room.only_new_sheet(before)
        self.assertEqual(self.room.request('/pulp', payload={
            'job_id': 'J', 'sheet_id': proof_sheet['sheet_id'], 'request_id': 'wet-proof',
        })[0], 409)
        self.assertEqual(self.collect(proof_sheet)[0], 409)

        before = self.room.sheets()
        status, foreign = self.room.print_page(1, 'Q-1', job_id='Q')
        self.assertEqual(status, 200, foreign)
        foreign_sheet = self.room.only_new_sheet(before)
        self.assertEqual(self.room.request('/pulp', payload={
            'job_id': 'J', 'sheet_id': foreign_sheet['sheet_id'], 'request_id': 'wet-foreign',
        })[0], 409)
        self.assertEqual(self.room.collect(foreign_sheet, 'J')[0], 409)

    def test_non_pulpable_job_uses_normal_collect_and_rejects_pulp(self):
        twins = seed_twins(self.room, pulpable=False)
        first, _ = twins['S']
        status, pulped = self.pulp(first, 'wet-normal')
        self.assertEqual((status, pulped.get('reason')), (409, 'job_not_pulpable'))
        status, receipt = self.collect(first)
        self.assertEqual(status, 200, receipt)
        self.assertEqual(len(self.room.sheets()), 2)

    def test_field_errors_and_unknown_references(self):
        twins = self.seed()
        first, _ = twins['S']
        for payload, reason in (
            ({'job_id': 'J', 'sheet_id': first['sheet_id'], 'request_id': ''}, 'invalid_request_id'),
            ({'job_id': 'J', 'sheet_id': '', 'request_id': 'wet'}, 'invalid_sheet_id'),
            ({'job_id': '', 'sheet_id': first['sheet_id'], 'request_id': 'wet'}, 'invalid_job_id'),
        ):
            with self.subTest(reason=reason):
                status, body = self.room.request('/pulp', payload=payload)
                self.assertEqual((status, body.get('reason')), (400, reason))
        status, body = self.room.request('/pulp', payload={
            'job_id': 'J', 'sheet_id': 'sheet-unknown', 'request_id': 'wet-unknown',
        })
        self.assertEqual((status, body.get('reason')), (404, 'unknown_sheet'))
        status, body = self.room.request('/pulp', payload={
            'job_id': 'absent', 'sheet_id': first['sheet_id'], 'request_id': 'wet-absent',
        })
        self.assertEqual(status, 404)

    def test_pulpable_publish_validation(self):
        status, body = self.room.request('/publish', payload={
            'job_id': 'bad', 'revision_id': 'reading-room', 'pages': ['x'], 'pulpable': 'true',
        })
        self.assertEqual((status, body.get('reason')), (400, 'invalid_pulpable'))
        status, job = self.room.request('/publish', payload={
            'job_id': 'plain', 'revision_id': 'reading-room', 'pages': ['x'],
        })
        self.assertEqual(status, 201, job)
        self.assertEqual(self.room.request('/jobs', job_id='plain')[0], 200)


if __name__ == '__main__':
    unittest.main()
