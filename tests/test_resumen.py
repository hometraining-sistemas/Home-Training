import unittest
from datetime import datetime
from pathlib import Path

from streamlit.testing.v1 import AppTest

from lib.utils import TZ, today_cl
from tests.memory_db import DB

ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(id='t1', full_name='Carlos', role='admin', active=True)


def base(with_services=True):
    day = str(today_cl())
    at = datetime.combine(today_cl(), datetime.min.time(), TZ).replace(hour=18).isoformat()
    student = lambda name: dict(full_name=name, nickname=name.split()[0])
    rows = dict(
        students=[], student_plans=[], attendance=[], blocks=[dict(id='bA', name='A', start_time='07:00:00', end_time='08:00:00')],
        profiles=[dict(id='t1', full_name='Carlos Fuentes', role='admin'), dict(id='t2', full_name='Valentina Ríos', role='teacher')],
        block_sessions=[dict(id='sA', session_date=day, status='scheduled', teacher_id='t1', blocks=dict(name='A', start_time='07:00:00', end_time='08:00:00'))],
        v_sesiones_resumen=[dict(session_id='sA', session_date=day, bloque='A', start_time='07:00:00', capacity=12, teacher_id='t1', inscritos=2, presentes=0)],
        enrollments=[dict(id='e1', block_session_id='sA', student_id='a', status='enrolled', students=student('Ana López')),
                     dict(id='e2', block_session_id='sA', student_id='b', status='enrolled', students=student('Bruno Díaz')),
                     dict(id='e3', block_session_id='sA', student_id='c', status='cancelled', students=student('Carla Paz'))],
        personal_sessions=[dict(id='p1', starts_at=at, teacher_id='t2', status='scheduled')],
        personal_session_students=[dict(id='pp1', personal_session_id='p1', student_id='d', external_name=None, attended=None, students=student('Diego Soto'))],
        activity_sessions=[], activity_enrollments=[], activity_attendance=[], service_sessions=[], service_participants=[], service_attendance=[])
    if with_services:
        rows['activity_sessions'] = [dict(id='y1', starts_at=at, teacher_id='t2', status='scheduled', activities=dict(name='Yoga'))]
        rows['activity_enrollments'] = [dict(id='ye1', session_id='y1', student_id=None, external_name='Paula', status='enrolled', students=None)]
    return DB(rows)


def run(db):
    app = AppTest.from_file(str(ROOT / 'views/resumen.py'), default_timeout=20)
    app.session_state['sb'] = db
    app.session_state['profile'] = ADMIN
    return app.run()


class ResumenTests(unittest.TestCase):
    def test_blocks_open_to_show_enrolled_students_and_total(self):
        app = run(base())
        self.assertFalse(app.exception)
        html = ' '.join(m.value for m in app.markdown)
        self.assertIn('<details class="ht-det">', html)
        self.assertIn('Ana López', html)
        self.assertIn('Bruno Díaz', html)
        self.assertNotIn('Carla Paz', html)  # inscripción cancelada
        self.assertIn('Total: 2 inscritos de 12 cupos', html)

    def test_personal_classes_and_services_show_people_and_teacher(self):
        html = ' '.join(m.value for m in run(base()).markdown)
        self.assertIn('Clases personalizadas de hoy', html)
        self.assertIn('Diego Soto', html)
        self.assertIn('Prof. Valentina Ríos', html)
        self.assertIn('Yoga', html)
        self.assertIn('Paula', html)

    def test_no_services_shows_no_hay(self):
        html = ' '.join(m.value for m in run(base(with_services=False)).markdown)
        self.assertIn('No hay servicios extra hoy.', html)


if __name__ == '__main__':
    unittest.main()
