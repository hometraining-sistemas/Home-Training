import unittest

from lib.staff_reporting import class_progress,progress,staff_record_summary,report_rows
from lib.staff_attendance import classes_on
from lib.utils import today_cl
from tests.test_staff_attendance import fixture


class StaffReportingTests(unittest.TestCase):
 def test_empty_and_partial_lists_never_look_complete(self):
  self.assertEqual(progress([])['label'],'Sin inscritos')
  self.assertEqual(progress([{},dict(status='absent')])['label'],'Lista parcial')
  self.assertEqual(progress([dict(status='absent')])['tone'],'ok')
 def test_saved_openbox_list_shows_admin_and_does_not_count_cancelled_students(self):
  database=fixture()
  database.rows['attendance']=[dict(id='mark',block_session_id='open',student_id='juan',status='present',recorded_by='admin',recorded_at='2026-11-13T10:00:00Z')]
  database.rows['enrollments'].append(dict(id='cancelled',block_session_id='open',student_id='ana',status='cancelled'))
  sessions=classes_on(database,today_cl());stats=class_progress(database,sessions)
  state=stats[('open_box','open')]
  self.assertEqual(state['label'],'Lista completa');self.assertEqual(state['total'],1)
  profiles={'admin':dict(full_name='Administración',role='admin'),'other':dict(full_name='Otro profesor',role='teacher')}
  report=report_rows(sessions,stats,profiles)
  self.assertIn('Administrador',next(r for r in report if r['Clase'].startswith('OpenBox'))['Registró'])
  summary=staff_record_summary(sessions,stats,profiles)
  admin=next(r for r in summary if r['Integrante'].startswith('Administración'))
  self.assertEqual(admin['Días de clase con registros propios'],1)
  other=next(r for r in summary if r['Integrante'].startswith('Otro profesor'))
  self.assertEqual(other['Clases con registros propios'],0)
 def test_progress_supports_all_modalities(self):
  database=fixture()
  database.rows['personal_session_students'][0].update(attended=False,recorded_by='teacher')
  database.rows['activity_attendance']=[dict(enrollment_id='activity-row',status='present',recorded_by='teacher')]
  database.rows['service_attendance']=[dict(id='sa',service_session_id='service',participant_id='service-row',status='present',recorded_by='teacher')]
  stats=class_progress(database,classes_on(database,today_cl()))
  for key in [('personal','personal'),('activity','activity'),('service','service')]:
   self.assertEqual(stats[key]['label'],'Lista completa')
   self.assertEqual(stats[key]['recorders'],['teacher'])
