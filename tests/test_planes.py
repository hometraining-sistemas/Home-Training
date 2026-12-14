import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

from lib.plan_admin import validar, resumen
from tests.memory_db import DB

ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(id='admin', full_name='Carlos', role='admin', active=True)
BASE = dict(name='12 Sesiones', category='open_box', price=57000, validity_days=30, months=1, unlimited=False,
            open_box_classes=12, personal_classes=0, recovery_sessions=0, max_age=0, weekly_limit=3, allowed_blocks=[], notes='', active=True)


def db():
    return DB(dict(
        plans=[dict(id='full', name='Full', category='open_box', open_box_classes=None, personal_classes=0, validity_days=30, months=1, price=69000,
                    recovery_sessions=0, max_age=None, weekly_limit=None, allowed_blocks=None, group_size=None, time_slot=None, notes=None, active=True),
               dict(id='viejo', name='Plan antiguo', category='open_box', open_box_classes=8, personal_classes=0, validity_days=30, months=1, price=30000,
                    recovery_sessions=0, max_age=None, weekly_limit=None, allowed_blocks=None, group_size=None, time_slot=None, notes=None, active=True)],
        student_plans=[dict(id='sp1', plan_id='full')], blocks=[dict(name='A', active=True), dict(name='B', active=True)]))


def app_for(database):
    app = AppTest.from_file(str(ROOT / 'views/planes.py'), default_timeout=20)
    app.session_state['sb'] = database
    app.session_state['profile'] = ADMIN
    return app.run()


class ValidationTests(unittest.TestCase):
    def test_valid_plan_is_normalized(self):
        registro, error = validar(dict(BASE, name='  12   Sesiones  '), [])
        self.assertIsNone(error)
        self.assertEqual((registro['name'], registro['weekly_limit'], registro['max_age'], registro['allowed_blocks']), ('12 Sesiones', 3, None, None))

    def test_unlimited_stores_null_classes(self):
        registro, _ = validar(dict(BASE, unlimited=True, open_box_classes=5), [])
        self.assertIsNone(registro['open_box_classes'])
        self.assertIn('OpenBox ilimitado', resumen(registro))

    def test_rejects_duplicates_and_empty_plans(self):
        self.assertIn('Ya existe', validar(dict(BASE, name='full'), [dict(id='x', name='Full')])[1])
        self.assertIsNone(validar(dict(BASE, name='Full'), [dict(id='x', name='Full')], plan_id='x')[1])
        self.assertIn('al menos 1 clase', validar(dict(BASE, open_box_classes=0), [])[1])
        self.assertIn('personalizado', validar(dict(BASE, category='personal', personal_classes=0), [])[1])
        self.assertIn('nombre', validar(dict(BASE, name='x'), [])[1])


class PageTests(unittest.TestCase):
    def test_lists_active_plans_and_protects_used_ones(self):
        app = app_for(db())
        self.assertFalse(app.exception)
        html = ' '.join(m.value for m in app.markdown)
        self.assertIn('Full', html)
        self.assertIn('1 asignado(s)', html)
        self.assertTrue(app.button(key='plan_del_full').disabled)
        self.assertFalse(app.button(key='plan_del_viejo').disabled)

    def test_create_plan(self):
        database = db()
        app = app_for(database)
        app.button(key='plan_new').click().run()
        app.text_input(key='plan_new_name').input('Estudiante verano')
        app.number_input(key='plan_new_price').set_value(30000)
        app.button(key='plan_new_ok').click().run()
        self.assertFalse(app.exception)
        nuevo = database.rows['plans'][-1]
        self.assertEqual((nuevo['name'], nuevo['price'], nuevo['open_box_classes'], nuevo['active']), ('Estudiante verano', 30000, 12, True))
        self.assertIn('Plan creado', app.success[0].value)

    def test_edit_and_deactivate(self):
        database = db()
        app = app_for(database)
        app.button(key='plan_edit_viejo').click().run()
        app.number_input(key='plan_viejo_price').set_value(32000)
        app.button(key='plan_viejo_ok').click().run()
        self.assertFalse(app.exception)
        self.assertEqual(database.rows['plans'][1]['price'], 32000)
        app.button(key='plan_toggle_viejo').click().run()
        self.assertFalse(database.rows['plans'][1]['active'])
        self.assertIn('desactivado', app.success[0].value)

    def test_delete_unused_plan(self):
        database = db()
        app = app_for(database)
        app.button(key='plan_del_viejo').click().run()
        app.button(key='plan_del_ok').click().run()
        self.assertFalse(app.exception)
        self.assertEqual([p['id'] for p in database.rows['plans']], ['full'])


if __name__ == '__main__':
    unittest.main()
