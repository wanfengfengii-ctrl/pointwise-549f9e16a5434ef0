from http.client import RemoteDisconnected

from tests.support import PressroomCase, report_scenario


class RecoveryTests(PressroomCase):
    def exercise_mixed_tray(self, movement, expected_order):
        self.publish()
        _, first = self.print_sheet(1, 'one')
        first_receipt = self.accept(first)
        _, third = self.print_sheet(3, 'three')
        controls = self.room.controls
        controls.configure('trial', clip='试夹')
        _, trial = self.print_sheet(2, 'trial', purpose='proof')
        controls.configure('official', drop_reply=True, jam_at_exit=True, clip='正夹')
        controls.pause_query('official')
        before = self.room.sheets()
        with self.assertRaises(RemoteDisconnected):
            self.room.print_page(2, 'official')
        formal = self.room.only_new_sheet(before)
        self.assertEqual((trial['position'], trial['body']), (formal['position'], formal['body']))
        count = self.room.landing_count()
        self.assertEqual(count, 4)
        original_order = [sheet['sheet_id'] for sheet in self.room.sheets()]
        jam = self.room.jam_for('official')
        controls.stage_clearance(jam, 'shuffle', movement)
        status, recovered = self.room.recover(jam)
        self.assertEqual((status, recovered['status'], recovered['disposition']),
                         (200, 'cleared', 'shuffle'))
        self.assertNotEqual([sheet['sheet_id'] for sheet in recovered['sheets']], original_order)
        self.assertCountEqual([sheet['sheet_id'] for sheet in recovered['sheets']], original_order)
        self.assertEqual(self.room.landing_count(), count)
        pair = [sheet for sheet in recovered['sheets'] if sheet['position'] == 2]
        labels = {trial['sheet_id']: '试印', formal['sheet_id']: '正式'}
        self.assertEqual([labels[sheet['sheet_id']] for sheet in pair], expected_order)
        tape = {sheet['sheet_id']: (sheet['mark'], sheet['clip']) for sheet in pair}
        self.assertEqual(tape, {sheet['sheet_id']: (sheet['mark'], sheet['clip']) for sheet in (trial, formal)})

        outcomes = {}
        for sheet in pair:
            label = labels[sheet['sheet_id']]
            code, response = self.room.collect(sheet)
            self.assertNotIn('receipt_id', response)
            outcomes[label] = response['status']
            if label == '试印':
                self.assertEqual((code, response.get('reason')), (409, 'proof_sheet'))
            else:
                self.assertEqual((code, response['status']), (202, 'pending'))
        self.assertEqual(self.room.collect(first), (200, first_receipt))
        self.accept(third)
        self.assertEqual(self.room.issue()[1]['missing_positions'], [2])

        controls.pause_query('official', False)
        self.room.reopen()
        status, original = self.room.print_page(2, 'official')
        self.assertEqual((status, original['status']), (200, 'landed'))
        self.assertEqual(self.room.print_page(3, 'official')[0], 409)
        self.assertEqual(self.room.landing_count(), count)
        self.assertEqual(self.room.collect(trial)[0], 409)
        receipt = self.accept(formal)
        self.assertEqual(self.room.collect(formal), (200, receipt))
        source = {'sheet_id': formal['sheet_id'], 'request_id': 'official',
                  'action_id': original['action_id'], 'landing_id': original['landing_id']}
        self.assertEqual(receipt['source'], source)
        self.assertEqual(self.room.query_rows('binding', 'SELECT COUNT(*) FROM accepted_pages WHERE position = 2'),
                         [(1,)])
        status, book = self.room.issue()
        self.assertEqual(status, 200)
        self.assertEqual([(page['position'], page['source']['sheet_id']) for page in book['pages']],
                         [(1, first['sheet_id']), (2, formal['sheet_id']), (3, third['sheet_id'])])
        self.assertEqual(book['pages'][1]['source'], source)
        self.assertEqual(self.room.request('/read', book_no=book['book_no']), (200, book))
        expected_outcomes = {'试印': 'rejected', '正式': 'pending'}
        self.assertEqual(outcomes, expected_outcomes)
        report_scenario('V6.actual_sheet_link', {'scan_order': expected_order, 'page': 2},
                        expected_outcomes, outcomes,
                        {'positions': [1, 2, 3], 'page_2': '正式', 'landings': 4},
                        {'positions': [page['position'] for page in book['pages']],
                         'page_2': labels[book['pages'][1]['source']['sheet_id']],
                         'landings': self.room.landing_count()},
                        ['paper/jams.py', 'paper/impressions.py', 'press/recovery.py',
                         'binding/intake.py', 'release/manifest.py'],
                        '分别在试印和正式物理动作前后取盘内实物差集，再以实落表和签发清单核对')

    def test_same_text_mixed_after_lost_reply(self):
        self.exercise_mixed_tray('rotate', ['试印', '正式'])

    def test_formal_first_after_reverse(self):
        self.exercise_mixed_tray('reverse', ['正式', '试印'])

    def test_recover_boundary(self):
        self.publish()
        self.print_sheet(1, 'one')
        controls = self.room.controls
        controls.configure('two', stop_at='fed')
        status, pending = self.room.print_page(2, 'two')
        self.assertEqual((status, pending['status']), (202, 'pending'))
        jam = self.room.jam_for('two')
        self.assertEqual(self.room.recover('unknown')[0], 404)
        self.assertEqual(self.room.recover(jam, tray_id='other')[0], 404)
        status, held = self.room.recover(jam)
        self.assertEqual((status, held['status']), (202, 'pending'))
        self.assertEqual(held['sheets'], self.room.sheets())
        self.assertEqual(self.room.landing_count(), 1)
        controls.stage_clearance(jam, 'land')
        self.assertEqual(self.room.recover(jam)[0], 400)
        self.assertEqual(self.room.landing_count(), 1)
        controls.stage_clearance(jam, 'discard', 'reverse')
        status, cleared = self.room.recover(jam)
        self.assertEqual((status, cleared['disposition']), (200, 'discard'))
        self.print_sheet(3, 'three')
        self.room.reopen()
        controls.stage_clearance(jam, 'land')
        status, replay = self.room.recover(jam)
        self.assertEqual((status, replay['disposition']), (200, 'discard'))
        self.assertEqual([sheet['position'] for sheet in replay['sheets']], [1, 3])
        self.assertEqual(self.room.landing_count(), 2)

    def test_clearance_can_land_one_pressed_sheet(self):
        self.publish()
        self.room.controls.configure('two', stop_at='pressed', clip='停夹')
        status, pending = self.room.print_page(2, 'two')
        self.assertEqual(status, 202)
        self.assertEqual(self.room.landing_count(), 0)
        jam = self.room.jam_for('two')
        self.room.reopen()
        self.room.controls.stage_clearance(jam, 'land')
        status, cleared = self.room.recover(jam)
        self.assertEqual((status, cleared['disposition']), (200, 'land'))
        self.assertEqual(len(cleared['sheets']), 1)
        actual = cleared['sheets'][0]
        self.assertEqual(actual['clip'], '停夹')
        self.assertEqual(self.room.collect(actual)[0], 202)
        status, printed = self.room.print_page(2, 'two')
        self.assertEqual((status, printed['action_id']), (200, pending['action_id']))
        self.assertEqual(self.accept(actual)['source']['landing_id'], printed['landing_id'])
        self.assertEqual(self.room.recover(jam), (200, cleared))
        self.assertEqual(self.room.landing_count(), 1)
