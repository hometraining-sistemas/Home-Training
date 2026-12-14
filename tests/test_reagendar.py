from datetime import date
import unittest

from lib.reagendar import reservas_reagendables

HOY = date(2026, 12, 10)


class Consulta:
    def __init__(self, filas):
        self.filas = filas

    def select(self, *_):
        return self

    def order(self, *_):
        return self

    def eq(self, campo, valor):
        self.filas = [f for f in self.filas if f[campo] == valor]
        return self

    def gte(self, campo, valor):
        self.filas = [f for f in self.filas if f[campo] >= valor]
        return self

    def lte(self, campo, valor):
        self.filas = [f for f in self.filas if f[campo] <= valor]
        return self

    def in_(self, campo, valores):
        self.filas = [f for f in self.filas if f[campo] in valores]
        return self

    def range(self, a, b):
        self.filas = self.filas[a:b + 1]
        return self

    def execute(self):
        return type('Respuesta', (), {'data': self.filas})()


class Base:
    def __init__(self, tablas):
        self.tablas = tablas

    def table(self, nombre):
        return Consulta(list(self.tablas[nombre]))


def clase(i, dia, hora, estado='scheduled'):
    return {'id': i, 'session_date': dia, 'status': estado, 'blocks': {'name': i.upper(), 'start_time': hora, 'end_time': '21:00:00'}}


def reserva(i, clase_id, alumno, estado='enrolled'):
    return {'id': i, 'block_session_id': clase_id, 'student_id': alumno, 'status': estado,
            'students': {'full_name': alumno.title(), 'nickname': alumno}}


class Reagendar(unittest.TestCase):
    def setUp(self):
        self.base = Base({
            'block_sessions': [clase('ayer', '2026-12-09', '08:00:00'), clase('hoy2', '2026-12-10', '19:00:00'),
                               clase('hoy1', '2026-12-10', '08:00:00'), clase('lejos', '2026-12-20', '08:00:00'),
                               clase('nula', '2026-12-11', '08:00:00', 'cancelled'),
                               clase('antigua', '2026-10-01', '08:00:00')],
            'enrollments': [reserva('r1', 'ayer', 'ana'), reserva('r2', 'hoy2', 'ana'), reserva('r3', 'hoy1', 'beto'),
                            reserva('r4', 'lejos', 'ana'), reserva('r5', 'nula', 'ana'), reserva('r6', 'hoy1', 'ana', 'cancelled'),
                            reserva('r7', 'hoy1', 'carla'), reserva('r8', 'ayer', 'beto'),
                            reserva('r9', 'hoy2', 'dani'), reserva('r10', 'antigua', 'beto')],
            'attendance': [{'id': 'a1', 'block_session_id': 'hoy1', 'student_id': 'carla', 'status': 'present'},
                           {'id': 'a2', 'block_session_id': 'ayer', 'student_id': 'beto', 'status': 'absent'},
                           {'id': 'a3', 'block_session_id': 'hoy2', 'student_id': 'dani', 'status': 'absent'},
                           {'id': 'a4', 'block_session_id': 'antigua', 'student_id': 'beto', 'status': 'absent'}],
        })

    def ids(self, *args):
        return [r['id'] for r, _, _ in reservas_reagendables(self.base, HOY, *args)]

    def test_sin_alumno_muestra_solo_hoy_y_manana(self):
        self.assertEqual(self.ids(), ['r3', 'r2', 'r9'])

    def test_con_alumno_muestra_todas_las_proximas(self):
        self.assertEqual(self.ids('ana'), ['r2', 'r4'])

    def test_omite_las_clases_a_las_que_asistio(self):
        self.assertEqual(self.ids('carla'), [])

    def test_incluye_las_faltas_recientes(self):
        resultado = reservas_reagendables(self.base, HOY, 'beto')
        self.assertEqual([(r['id'], falto) for r, _, falto in resultado], [('r8', True), ('r3', False)])
        self.assertEqual([falto for _, _, falto in reservas_reagendables(self.base, HOY, 'dani')], [True])



class FutureDateTests(unittest.TestCase):
    def test_future_day_without_open_list_offers_active_blocks(self):
        from datetime import timedelta
        from lib.schedule import reschedule_options
        from tests.memory_db import DB
        blocks = [dict(id='bA', name='A', start_time='07:00:00', end_time='08:00:00', capacity=12, weekdays=[1, 2, 3, 4, 5, 6, 7], active=True)]
        db = DB(dict(blocks=blocks, block_sessions=[], enrollments=[]))
        options, reasons = reschedule_options(db, HOY + timedelta(days=20), 'hoy1', 'ana')
        self.assertEqual([(o['name'], o['session_id'], o['free']) for o in options], [('A', None, 12)])
        self.assertEqual(reasons['active'], 1)

if __name__ == '__main__':
    unittest.main()


class DialogoReagendarCalendarioTests(unittest.TestCase):
    """El diálogo usa el calendario de días con clases, igual que Crear mensaje."""

    def test_default_day_is_next_openbox_day_and_only_class_days_are_offered(self):
        from datetime import date
        from unittest.mock import patch, MagicMock
        from streamlit.testing.v1 import AppTest

        def script():
            from datetime import date
            from unittest.mock import MagicMock, patch
            import streamlit as st
            sb = MagicMock()
            # Bloques OpenBox activos solo lunes (1) y miércoles (3).
            sb.table.return_value.select.return_value.eq.return_value.execute.return_value.data = [
                dict(start_time='08:00:00', weekdays=[1, 3], active=True),
                dict(start_time='19:00:00', weekdays=[3], active=True)]
            enr = dict(id='e1', student_id='a1', students=dict(full_name='Ana López', nickname='Ana'))
            ses = dict(id='s1', session_date='2026-12-15', blocks=dict(name='A'))  # martes
            with patch('lib.reservation_actions.db', return_value=sb), \
                    patch('lib.reservation_actions.today_cl', return_value=date(2026, 12, 14)), \
                    patch('lib.reservation_actions.reschedule_options',
                          side_effect=lambda sb, day, *a: (st.session_state.setdefault('dias', []).append(str(day)) or ([], dict(active=1, full=1, cancelled=0, current=0, past=0, already=0)))):
                from lib.reservation_actions import dlg_reagendar
                dlg_reagendar(enr, ses)

        app = AppTest.from_function(script, default_timeout=30).run()
        self.assertFalse(app.exception)
        # La reserva era el martes 15: el primer día con clases desde ahí es el miércoles 16.
        self.assertEqual(app.session_state['dias'], ['2026-12-16'])

    def test_openbox_days_lists_only_days_with_active_blocks(self):
        from datetime import date
        from lib.class_calendar import openbox_days
        blocks = [dict(start_time='19:00:00', weekdays=[3], active=True), dict(start_time='08:00:00', weekdays=[1, 3], active=True),
                  dict(start_time='10:00:00', weekdays=[2], active=False)]
        self.assertEqual(openbox_days(blocks, date(2026, 12, 14), days=3),
                         [(date(2026, 12, 14), ['08:00']), (date(2026, 12, 16), ['08:00', '19:00'])])
