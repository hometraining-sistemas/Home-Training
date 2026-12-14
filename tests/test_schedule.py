import copy
import unittest
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from lib.schedule import reschedule_options
from lib.utils import TZ
from lib.whatsapp import rank_students
from tests.test_registration_flow import FakeDB, BLOCKS

ROOT = Path(__file__).resolve().parents[1]


class RankingTests(unittest.TestCase):
    def test_exact_names_and_accents_are_ranked_first(self):
        students = [dict(id='a', full_name='Ana Pérez', nickname='Ana'),
                    dict(id='b', full_name='Juan Pérez', nickname='Juan'),
                    dict(id='c', full_name='Juan Pedro González', nickname='JP')]
        self.assertEqual(rank_students('JUÁN PÉREZ', students)[0]['id'], 'b')
        self.assertEqual(rank_students('jp', students)[0]['id'], 'c')

    def test_prefix_and_typos_prefer_the_closest_names(self):
        students = [dict(id='a', full_name='Zacarías Soto', nickname='Zaca'),
                    dict(id='b', full_name='Juan Pérez', nickname='Juan'),
                    dict(id='c', full_name='Juan Pedro', nickname='Juan P')]
        self.assertEqual(rank_students('Juán Pere', students)[0]['id'], 'b')
        self.assertNotEqual(rank_students('Juan', students)[0]['id'], 'a')


class DestinationTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.db.rows = copy.deepcopy(self.db.rows)
        self.day = date(2026, 11, 20)
        self.now = datetime(2026, 11, 12, 12, tzinfo=TZ)
        self.db.rows['blocks'] = [{**BLOCKS[0], 'active': True}]
        self.db.rows['block_sessions'] = []

    def test_active_schedule_is_available_without_generated_session(self):
        options, reasons = reschedule_options(self.db, self.day, 'source', 'juan', self.now)
        self.assertEqual(len(options), 1)
        self.assertIsNone(options[0]['session_id'])
        self.assertEqual(options[0]['free'], 3)
        self.assertEqual(reasons['active'], 1)

    def test_inactive_schedule_is_excluded(self):
        self.db.rows['blocks'][0]['active'] = False
        options, reasons = reschedule_options(self.db, self.day, 'source', 'juan', self.now)
        self.assertEqual(options, [])
        self.assertEqual(reasons['active'], 0)

    def test_current_cancelled_and_full_sessions_are_explained(self):
        for state, capacity, source, expected in [('scheduled', 1, 'other', 'full'), ('cancelled', 3, 'other', 'cancelled'), ('scheduled', 3, 'dest', 'current')]:
            self.db.rows['block_sessions'] = [dict(id='dest', block_id='block', capacity=capacity, status=state, session_date=str(self.day))]
            self.db.rows['enrollments'] = [dict(block_session_id='dest', student_id='ana', status='enrolled')]
            options, reasons = reschedule_options(self.db, self.day, source, 'juan', self.now)
            self.assertEqual(options, [])
            self.assertEqual(reasons[expected], 1)

    def test_date_must_match_active_weekdays(self):
        self.db.rows['blocks'][0]['weekdays'] = [1]
        options, reasons = reschedule_options(self.db, self.day, 'source', 'juan', self.now)
        self.assertEqual(options, [])
        self.assertEqual(reasons['active'], 0)


class ScheduleScreenTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        self.db.rows = copy.deepcopy(self.db.rows)
        self.db.rows['blocks'][0].update(active=True, cancel_days_before=1, cancel_until='19:00')
        self.db.rows['time_slots'] = [dict(id='slot', kind='peak', start_time='07:00', end_time='09:00', active=True)]
        self.app = AppTest.from_file(str(ROOT / 'views/bloques.py'))
        self.app.session_state['profile'] = dict(id='admin', role='admin')
        self.app.session_state['sb'] = self.db

    def test_block_toggle_persists_and_shows_new_state(self):
        with patch('lib.auth.db', return_value=self.db), patch('lib.schedule_ui.db', return_value=self.db):
            self.app.run()
            self.assertFalse(self.app.exception)
            self.assertTrue(self.app.toggle[0].value)
            self.app.toggle[0].set_value(False).run()
            self.assertFalse(self.app.exception)
            self.assertFalse(self.db.rows['blocks'][0]['active'])
            self.assertFalse(self.app.toggle[0].value)
            self.assertTrue(any('Inactivo' in m.value for m in self.app.markdown))
            self.app.toggle[0].set_value(True).run()
            self.assertTrue(self.db.rows['blocks'][0]['active'])

    def test_personalized_slot_has_a_working_toggle(self):
        with patch('lib.auth.db', return_value=self.db), patch('lib.schedule_ui.db', return_value=self.db):
            self.app.session_state['schedule_section'] = 'Personalizados'
            self.app.run()
            self.app.toggle[0].set_value(False).run()
            self.assertFalse(self.app.exception)
            self.assertFalse(self.db.rows['time_slots'][0]['active'])


if __name__ == '__main__':
    unittest.main()
