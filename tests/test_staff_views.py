import unittest
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest
from tests.test_staff_attendance import fixture
from lib.utils import today_cl

ROOT=Path(__file__).resolve().parents[1]


class StaffViewsTests(unittest.TestCase):
 def test_existing_teacher_editor_has_editable_access_email(self):
  database=fixture()
  database.rows['profiles']=[dict(id='teacher',full_name='Profe',role='teacher',active=True,created_at='2026-01-01T10:00:00Z')]
  app=AppTest.from_file(str(ROOT/'views/profesores.py'),default_timeout=10)
  app.session_state['sb']=database;app.session_state['profile']=dict(id='admin',role='admin',full_name='Admin')
  with patch('lib.staff_accounts.configured',return_value=True),patch('lib.staff_accounts.account_emails',return_value={'teacher':'old@test.invalid'}),patch('lib.staff_accounts.account_details',return_value={'email':'old@test.invalid'}):
   app.run()
   app.button(key='edit_account_teacher').click().run()
  self.assertFalse(app.exception)
  email=next(i for i in app.text_input if i.label=='Correo de acceso')
  self.assertEqual(email.value,'old@test.invalid')
  self.assertFalse(email.disabled)
 def test_students_list_exposes_uncovered_attendance_filter(self):
  database=fixture()
  database.rows['enrollments'][0].update(student_plan_id=None,block_sessions={'session_date':str(today_cl()),'blocks':{'name':'A'}})
  database.rows['attendance']=[dict(id='mark',student_id='juan',block_session_id='open',student_plan_id=None,status='present')]
  app=AppTest.from_file(str(ROOT/'views/alumnos.py'),default_timeout=10)
  app.session_state['sb']=database;app.session_state['profile']=dict(id='admin',role='admin',full_name='Admin')
  app.run()
  self.assertFalse(app.exception)
  app.pills(key='filtro_alumnos').set_value('Clases por regularizar').run()
  self.assertFalse(app.exception)
  self.assertTrue(any('1 asistencia(s) por regularizar' in c.value for c in app.caption))
  self.assertTrue(any(b.key=='ver_juan' for b in app.button))
  self.assertFalse(any(b.key=='ver_ana' for b in app.button))
