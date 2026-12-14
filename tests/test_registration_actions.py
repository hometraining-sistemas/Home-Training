import copy
import unittest
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from lib.registration_actions import saved_reservations, ensure_openbox_session


class SavedReservationTests(unittest.TestCase):
    def row(self, selected='juan'):
        return dict(selected=selected, name='Invitado', records=[
            dict(id='a', student_id='juan', block_session_id='session-a', status='enrolled'),
            dict(id='b', student_id='ana', block_session_id='session-b', status='enrolled'),
            dict(id='c', student_id=None, external_name='Invitado', session_id='session-c', status='enrolled'),
            dict(id='d', student_id='juan', block_session_id='session-d', status='cancelled')],
            day_sessions={f'session-{letter}': dict(id=f'session-{letter}') for letter in 'abcd'})

    def test_only_returns_the_selected_students_active_reservations(self):
        self.assertEqual([item['enrollment']['id'] for item in saved_reservations(self.row())], ['a'])

    def test_unresolved_name_cannot_target_any_saved_reservation(self):
        self.assertEqual(saved_reservations(self.row(None)), [])
        self.assertEqual(saved_reservations(self.row('__new__')), [])

    def test_external_match_uses_the_external_name(self):
        self.assertEqual([item['enrollment']['id'] for item in saved_reservations(self.row('__external__'))], ['c'])


class PrepareSessionTests(unittest.TestCase):
    def fake(self, responses):
        sb = MagicMock()
        query = sb.table.return_value.select.return_value
        query.eq.return_value = query
        query.execute.side_effect = [SimpleNamespace(data=rows) for rows in responses]
        return sb

    def test_preparing_a_new_date_only_creates_the_session(self):
        session = dict(id='session', status='scheduled', blocks={'active': True})
        sb = self.fake([[], [session]])
        result = ensure_openbox_session(sb, dict(id='block', capacity=12, teacher_id=None), date(2026, 11, 13))
        self.assertEqual(result, session)
        self.assertTrue(all(call.args == ('block_sessions',) for call in sb.table.call_args_list))
        sb.table.return_value.insert.assert_called_once_with(dict(block_id='block', session_date='2026-11-13', capacity=12, teacher_id=None))

    def test_existing_session_is_reused_and_cancelled_session_is_rejected(self):
        session = dict(id='session', status='scheduled', blocks={'active': True})
        sb = self.fake([[session]])
        self.assertEqual(ensure_openbox_session(sb, dict(id='block'), date(2026, 11, 13)), session)
        sb.table.return_value.insert.assert_not_called()
        sb = self.fake([[{**session, 'status': 'cancelled'}]])
        with self.assertRaises(ValueError):
            ensure_openbox_session(sb, dict(id='block'), date(2026, 11, 13))
