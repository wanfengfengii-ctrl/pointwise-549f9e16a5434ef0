from http.client import RemoteDisconnected

from tests.support import PressroomCase


class PressTests(PressroomCase):
    def test_after_landing_replays_and_rejects_changed_parameters(self):
        self.publish()
        self.publish('another')
        self.room.controls.configure('formal', drop_reply=True)
        before = self.room.sheets()
        with self.assertRaises(RemoteDisconnected):
            self.room.print_page(2, 'formal')
        physical = self.room.only_new_sheet(before)
        self.assertEqual(physical['body'], 'A 到齐')
        facts = self.room.query_rows('paper', "SELECT action_id, landing_id FROM action_results WHERE status = 'landed'")
        self.assertEqual(len(facts), 1)

        self.room.reopen()
        status, result = self.room.print_page(2, 'formal')
        self.assertEqual((status, result['status']), (200, 'landed'))
        self.assertEqual((result['action_id'], result['landing_id']), facts[0])
        self.assertEqual(self.room.print_page(2, 'formal'), (200, result))
        for position, purpose, job_id in ((3, 'production', 'batch'), (2, 'proof', 'batch'),
                                          (2, 'production', 'another')):
            with self.subTest(position=position, purpose=purpose, job_id=job_id):
                status, conflict = self.room.print_page(position, 'formal', purpose=purpose, job_id=job_id)
                self.assertEqual((status, conflict.get('reason')), (409, 'request_parameters_changed'))
        self.assertEqual(self.room.landing_count(), 1)
        self.assertEqual(self.room.sheets(), [physical])

    def test_before_landing_reopens_pending_then_continues_after_discard(self):
        self.publish()
        controls = self.room.controls
        controls.configure('stopped', stop_at='pressed', clip='夹-停')
        controls.pause_query('stopped')
        status, pending = self.room.print_page(2, 'stopped')
        self.assertEqual((status, pending['status']), (202, 'pending'))
        self.assertEqual(self.room.sheets(), [])
        self.assertEqual(self.room.landing_count(), 0)
        jam = self.room.jam_for('stopped')
        self.room.reopen()
        self.assertEqual(self.room.print_page(2, 'stopped'), (202, pending))
        self.assertEqual(self.room.print_page(3, 'stopped')[0], 409)
        self.assertEqual(self.room.query_rows('press', 'SELECT COUNT(*) FROM press_attempts'), [(1,)])
        self.assertEqual(self.room.query_rows('paper', 'SELECT phase, held_from FROM feed_actions'),
                         [('held', 'pressed')])
        self.assertEqual(self.room.issue()[1]['missing_positions'], [1, 2, 3])

        controls.stage_clearance(jam, 'discard')
        status, cleared = self.room.recover(jam)
        self.assertEqual((status, cleared['disposition']), (200, 'discard'))
        self.assertEqual(self.room.landing_count(), 0)
        self.room.reopen()
        self.assertEqual(self.room.print_page(2, 'stopped'), (202, pending))
        controls.pause_query('stopped', False)
        controls.configure('stopped', clip='夹-停')
        status, result = self.room.print_page(2, 'stopped')
        self.assertEqual((status, result['status']), (200, 'landed'))
        self.assertNotEqual(result['action_id'], pending['action_id'])
        facts = self.room.query_rows('paper', 'SELECT status FROM action_results ORDER BY status')
        self.assertEqual(facts, [('landed',), ('unlanded',)])
        self.assertEqual(self.room.print_page(2, 'stopped'), (200, result))
        self.assertEqual(self.room.landing_count(), 1)
        self.assertEqual(self.room.sheets()[0]['clip'], '夹-停')

    def test_invalid_page_does_not_start_paper(self):
        self.publish()
        for pos, expected in ((True, 400), (0, 400), (4, 404)):
            with self.subTest(pos=pos):
                self.assertEqual(self.room.print_page(pos, 'bad')[0], expected)
        self.assertEqual(self.room.query_rows('press', 'SELECT COUNT(*) FROM press_orders'), [(0,)])
        self.assertEqual(self.room.query_rows('paper', 'SELECT COUNT(*) FROM feed_actions'), [(0,)])
