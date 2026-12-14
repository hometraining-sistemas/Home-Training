import unittest
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest
from lib.teacher_presence import summary,presence_panel
from lib.utils import today_cl
from tests.test_staff_attendance import fixture


def presence_app():
 import streamlit as st
 from lib.teacher_presence import presence_panel
 presence_panel(st.session_state['sb'],[dict(id='teacher',role='teacher',full_name='Profe'),dict(id='admin',role='admin',full_name='Admin')])


class PresenceTests(unittest.TestCase):
 def test_class_and_morning_are_one_attended_date_and_void_is_excluded(self):
  items=[dict(teacher_id='teacher',work_date='2026-11-13',scope='class',status='confirmed'),dict(teacher_id='teacher',work_date='2026-11-13',scope='morning',status='confirmed'),dict(teacher_id='teacher',work_date='2026-11-12',scope='day',status='void'),dict(teacher_id='teacher',work_date='2026-11-11',scope='afternoon',status='absent')]
  row=summary(items,[dict(id='teacher',role='teacher',full_name='Profe')])[0]
  self.assertEqual(row['Días con asistencia confirmada'],1)
  self.assertEqual(row['Clases confirmadas'],1)
  self.assertEqual(row['Mañanas confirmadas'],1)
  self.assertEqual(row['Registros de ausencia confirmada'],1)
 def test_no_records_does_not_mean_absence(self):
  row=summary([],[dict(id='teacher',role='teacher',full_name='Profe')])[0]
  self.assertEqual(row['Registros de ausencia confirmada'],0)
 def test_admin_can_confirm_morning_without_salary_fields(self):
  database=fixture();calls=[]
  def rpc(name,payload):
   def execute():
    calls.append((name,payload))
    database.rows['teacher_presence']=[dict(id='confirmation',teacher_id='teacher',work_date=str(today_cl()),scope='morning',status='confirmed',class_kind=None,session_id=None,class_label=None,note='',confirmed_by='admin',confirmed_at='2026-11-13T12:00:00Z')]
    return SimpleNamespace(data='confirmation')
   return SimpleNamespace(execute=execute)
  database.rpc=rpc
  app=AppTest.from_function(presence_app,default_timeout=10)
  app.session_state['sb']=database;app.session_state['profile']=dict(id='admin',role='admin')
  app.run()
  app.selectbox(key='presence_scope').set_value('morning').run()
  next(b for b in app.button if b.label=='Guardar confirmación').click().run()
  self.assertFalse(app.exception)
  self.assertEqual(calls[0][0],'save_teacher_presence')
  self.assertEqual(calls[0][1]['p_scope'],'morning')
  self.assertIsNone(calls[0][1]['p_session_id'])
  self.assertFalse(app.number_input)
  self.assertTrue(any(s.value=='Confirmación guardada.' for s in app.success))
