import unittest
from datetime import datetime
from streamlit.testing.v1 import AppTest
from tests.test_payments import PaymentDB
from lib.staff_attendance import classes_on,roster
from lib.utils import today_cl


def fixture():
 database=PaymentDB();day=today_cl();stamp=f'{day}T10:00:00-03:00'
 database.rows.update(profiles=[dict(id='teacher',full_name='Profe de prueba'),dict(id='other',full_name='Otro profesor')],
 block_sessions=[dict(id='open',session_date=str(day),teacher_id='other',status='scheduled',blocks=dict(name='A',start_time='08:00',end_time='09:00'))],
 personal_sessions=[dict(id='personal',starts_at=stamp,teacher_id='other',status='scheduled')],
 activity_sessions=[dict(id='activity',starts_at=stamp,teacher_id='other',status='scheduled',activities=dict(name='Spinning'))],
 service_sessions=[dict(id='service',service_id='recovery',starts_at=stamp,teacher_id='other',extra_services=dict(name='Recovery'))],
 enrollments=[dict(id='enroll',student_id='juan',block_session_id='open',status='enrolled',students=dict(full_name='Juan Pérez',nickname='Juan'))],
 attendance=[],personal_session_students=[dict(id='personal-row',student_id='juan',personal_session_id='personal',external_name=None,attended=None,recorded_by=None,recorded_at=None,students=dict(full_name='Juan Pérez',nickname='Juan'))],
 activity_enrollments=[dict(id='activity-row',student_id='juan',session_id='activity',status='enrolled',external_name=None,students=dict(full_name='Juan Pérez',nickname='Juan'))],activity_attendance=[],
 service_participants=[dict(id='service-row',service_id='recovery',student_id='juan',active=True,external_name=None,students=dict(full_name='Juan Pérez',nickname='Juan'))],service_attendance=[])
 return database


def portal_app():
 import streamlit as st
 from lib.staff_attendance import ROOT
 st.navigation([st.Page(ROOT/'views/asistencia.py',default=True),st.Page(ROOT/'views/clase_asistencia.py',url_path='clase-asistencia')],position='hidden').run()


class AttendanceTests(unittest.TestCase):
 def test_all_modalities_include_other_teachers_classes(self):
  database=fixture();items=classes_on(database,today_cl())
  self.assertEqual({s['kind'] for s in items},{'open_box','personal','activity','service'})
  self.assertTrue(all(s['teacher_id']=='other' for s in items))
  self.assertFalse({'payments','student_contacts','student_billing'}&set(database.queries))
 def test_roster_identifiers_match_modalities(self):
  database=fixture();people={s['kind']:roster(database,s) for s in classes_on(database,today_cl())}
  self.assertEqual(people['open_box'][0]['id'],'juan')
  self.assertEqual(people['personal'][0]['id'],'personal-row')
  self.assertEqual(people['activity'][0]['id'],'activity-row')
  self.assertEqual(people['service'][0]['id'],'service-row')
 def test_openbox_counts_exclude_cancelled_and_empty_blocks_stay_accessible(self):
  database=fixture()
  database.rows['block_sessions'].append(dict(id='empty',session_date=str(today_cl()),teacher_id='other',status='scheduled',blocks=dict(name='Vacío',start_time='09:00',end_time='10:00')))
  database.rows['enrollments'].append(dict(id='cancelled',student_id='ana',block_session_id='empty',status='cancelled'))
  counts={s['id']:s['enrolled_count'] for s in classes_on(database,today_cl()) if s['kind']=='open_box'}
  self.assertEqual(counts,{'open':1,'empty':0})
  app=AppTest.from_function(portal_app,default_timeout=10)
  app.session_state['sb']=database;app.session_state['profile']=dict(id='teacher',role='teacher',full_name='Profe')
  app.run()
  self.assertTrue(any(c.value=='1 alumno inscrito' for c in app.caption))
  self.assertTrue(any(c.value=='0 alumnos inscritos' for c in app.caption))
  app.button(key='staff_open_open_boxempty').click().run()
  self.assertFalse(app.error)
  self.assertTrue(any(b.label=='Añadir persona sin reserva' and not b.disabled for b in app.button))
 def test_saved_openbox_attendance_keeps_student_identifier(self):
  database=fixture()
  database.rows['attendance']=[dict(id='attendance-record',block_session_id='open',student_id='juan',status='present',recorded_by='teacher',recorded_at='2026-11-13T10:00:00-03:00')]
  person=roster(database,dict(kind='open_box',id='open'))[0]
  self.assertEqual(person['id'],'juan')
  self.assertEqual(person['student_id'],'juan')
  self.assertEqual(person['status'],'present')
  self.assertEqual(person['recorded_by'],'teacher')
 def test_saved_service_attendance_keeps_participant_identifier(self):
  database=fixture()
  database.rows['service_attendance']=[dict(id='attendance-record',service_session_id='service',participant_id='service-row',status='absent',recorded_by='teacher',recorded_at='2026-11-13T10:00:00-03:00')]
  person=roster(database,dict(kind='service',id='service',service_id='recovery'))[0]
  self.assertEqual(person['id'],'service-row')
  self.assertEqual(person['student_id'],'juan')
  self.assertEqual(person['status'],'absent')
 def test_teacher_portal_can_open_another_teachers_list(self):
  app=AppTest.from_function(portal_app,default_timeout=10);database=fixture()
  app.session_state['sb']=database;app.session_state['profile']=dict(id='teacher',role='teacher',full_name='Profe de prueba')
  app.run();self.assertFalse(app.exception)
  self.assertEqual(sum(b.label=='Abrir lista' for b in app.button),4)
  app.button(key='staff_open_open_boxopen').click().run()
  self.assertFalse(app.exception)
  self.assertTrue(any(b.label=='Añadir persona sin reserva' for b in app.button))
  self.assertTrue(any(p.label=='Asistencia' for p in app.pills))
 def test_teacher_can_reopen_openbox_with_saved_attendance(self):
  app=AppTest.from_function(portal_app,default_timeout=10);database=fixture()
  database.rows['attendance']=[dict(id='attendance-record',block_session_id='open',student_id='juan',status='present',recorded_by='teacher',recorded_at='2026-11-13T10:00:00-03:00')]
  app.session_state['sb']=database;app.session_state['profile']=dict(id='teacher',role='teacher',full_name='Profe de prueba')
  app.run()
  app.button(key='staff_open_open_boxopen').click().run()
  self.assertFalse(app.exception)
  self.assertFalse(app.error)
  self.assertEqual(app.pills[0].value,'present')
  self.assertTrue(app.pills[0].disabled)
 def test_class_has_own_route_and_return_restores_agenda_filter(self):
  app=AppTest.from_function(portal_app,default_timeout=10)
  app.session_state['sb']=fixture();app.session_state['profile']=dict(id='teacher',role='teacher',full_name='Profe')
  app.run()
  app.pills(key='staff_kind').set_value('open_box').run()
  app.button(key='staff_open_open_boxopen').click().run()
  self.assertFalse(app.exception)
  self.assertEqual(app.query_params['clase'],'open')
  self.assertEqual(app.query_params['modalidad'],'open_box')
  next(b for b in app.button if b.label=='Volver a las clases').click().run()
  self.assertFalse(app.exception)
  self.assertEqual(app.pills(key='staff_kind').value,'open_box')
  self.assertEqual(app.date_input(key='staff_day').value,today_cl())
  self.assertTrue(any(b.key=='staff_open_open_boxopen' for b in app.button))
  self.assertNotIn('clase',app.query_params)


def walkin_app():
 from lib.staff_attendance import walkin_dialog
 walkin_dialog(dict(id='open',kind='open_box',title='OpenBox A',hour='08:00'),[],'fictitious-request')


class WalkinRowsTests(unittest.TestCase):
 def app(self):
  from types import SimpleNamespace
  database=fixture();database.calls=[]
  def rpc(name,payload):
   def execute():
    database.calls.append((name,payload))
    return SimpleNamespace(data=payload['p_student_id'])
   return SimpleNamespace(execute=execute)
  database.rpc=rpc
  app=AppTest.from_function(walkin_app)
  app.session_state['sb']=database;app.session_state['profile']=dict(id='teacher',role='teacher',full_name='Profe')
  app.run()
  return app,database
 def test_can_add_and_remove_search_rows(self):
  app,_=self.app()
  app.selectbox[0].select(app.selectbox[0].options[0]).run()
  app.button(key='walkin_more_fictitious-request').click().run()
  self.assertEqual(len(app.selectbox),2)
  self.assertIsNotNone(app.selectbox[0].value)
  next(b for b in app.button if b.label=='Quitar' and not b.disabled).click().run()
  self.assertEqual(len(app.selectbox),1)
 def test_duplicate_students_are_rejected_before_writing(self):
  app,database=self.app()
  app.button(key='walkin_more_fictitious-request').click().run()
  for box in app.selectbox:box.select(box.options[0])
  app.run()
  next(b for b in app.button if b.label.startswith('Añadir 2 alumnos')).click().run()
  self.assertFalse(database.calls)
  self.assertTrue(any('repetido' in e.value for e in app.error))
 def test_adds_each_selected_student_once(self):
  app,database=self.app()
  app.button(key='walkin_more_fictitious-request').click().run()
  app.selectbox[0].select(app.selectbox[0].options[0]);app.selectbox[1].select(app.selectbox[1].options[1]);app.run()
  next(b for b in app.button if b.label.startswith('Añadir 2 alumnos')).click().run()
  self.assertFalse(app.exception)
  self.assertEqual(len(database.calls),2)
  self.assertEqual({payload['p_student_id'] for _,payload in database.calls},{'juan','ana'})
