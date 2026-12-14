import unittest
from pathlib import Path
from types import SimpleNamespace

from streamlit.testing.v1 import AppTest

from tests.test_payments import PaymentDB, Query
from lib.utils import today_cl

ROOT = Path(__file__).resolve().parents[1]
ADMIN = dict(id='admin', role='admin', full_name='Admin', active=True)


def _get(row, field):
    value = row
    for part in field.split('.'):
        value = (value or {}).get(part)
    return value


class ServiceQuery(Query):
    """Añade lo que usan los servicios: negación, rangos, campos anidados y escrituras."""
    def __init__(self, database, table):
        super().__init__(database, table)
        self.negate, self.write = False, None

    @property
    def not_(self):
        self.negate = True
        return self

    def is_(self, field, value):
        negate, self.negate = self.negate, False
        self.filters.append(lambda row: (_get(row, field) is None) != negate)
        return self

    def eq(self, field, value):
        self.filters.append(lambda row: _get(row, field) == value)
        return self

    def gte(self, field, value):
        self.filters.append(lambda row: str(_get(row, field)) >= str(value))
        return self

    def lte(self, field, value):
        self.filters.append(lambda row: str(_get(row, field)) <= str(value))
        return self

    def neq(self, field, value):
        self.filters.append(lambda row: _get(row, field) != value)
        return self

    def lt(self, field, value):
        self.filters.append(lambda row: str(_get(row, field)) < str(value))
        return self

    def upsert(self, rows, **kwargs):
        self.write = ('upsert', rows, kwargs)
        return self

    def update(self, values):
        self.write = ('update', values, None)
        return self

    def insert(self, rows, **kwargs):
        self.write = ('insert', rows, kwargs)
        return self

    def execute(self):
        if self.write:
            self.database.writes.append((self.table, *self.write))
            return SimpleNamespace(data=self.write[1] if self.write[0] == 'upsert' else [])
        return super().execute()


class ServiceDB(PaymentDB):
    def __init__(self):
        super().__init__()
        self.writes = []
        year = today_cl().year
        stamp = f'{today_cl()}T19:00:00-03:00'
        self.rows.update(
            payments=[],
            activities=[dict(id='act-box', name='Box', active=True), dict(id='act-yoga', name='Yoga', active=True),
                        dict(id='act-spin', name='Spinning', active=True)],
            extra_services=[dict(id='box', name='Box', price=20000, price_external=30000, billing_mode='monthly', active=True, activity_id='act-box'),
                            dict(id='yoga', name='Yoga', price=5000, price_external=8000, billing_mode='per_class', active=True, activity_id='act-yoga')],
            activity_sessions=[dict(id='s-box', activity_id='act-box', starts_at=stamp, duration_minutes=60, capacity=10, teacher_id=None,
                                    status='scheduled', activities=dict(name='Box'), profiles=None)],
            activity_enrollments=[
                dict(id='e-box', student_id='juan', external_name=None, status='enrolled', students=dict(full_name='Juan Pérez', nickname='Juan'),
                     activity_sessions=dict(starts_at=stamp, status='scheduled', activity_id='act-box')),
                dict(id='e-yoga', student_id=None, external_name='Pedro', status='enrolled', students=None,
                     activity_sessions=dict(starts_at=stamp, status='scheduled', activity_id='act-yoga'))],
            service_participants=[], profiles=[dict(id='admin', full_name='Admin', active=True)])
        self.year = year

    def table(self, name):
        return ServiceQuery(self, name)

    def rpc(self, name, values):
        self.calls.append((name, values))
        return SimpleNamespace(execute=lambda: SimpleNamespace(data={'inserted': 1}))


def app_for(path, database):
    app = AppTest.from_file(str(ROOT / path), default_timeout=15)
    app.session_state['sb'] = database
    app.session_state['profile'] = ADMIN
    return app


class ServicePageTests(unittest.TestCase):
    def test_lists_services_and_activity_without_price(self):
        app = app_for('views/servicios.py', ServiceDB()).run()
        self.assertFalse(app.exception)
        text = ' '.join(m.value for m in app.markdown) + ' '.join(c.value for c in app.caption)
        self.assertIn('Box', text)
        self.assertIn('Sin precio configurado', text)

    def test_create_service_uses_single_transaction(self):
        database = ServiceDB()
        app = app_for('views/servicios.py', database).run()
        app.text_input[0].input('Yoga nocturno')
        app.number_input[0].set_value(25000)
        next(b for b in app.button if b.label == 'Crear servicio').click().run()
        self.assertFalse(app.exception)
        name, values = database.calls[-1]
        self.assertEqual(name, 'save_extra_service')
        self.assertEqual((values['p_name'], values['p_price'], values['p_billing_mode'], values['p_activity_id']),
                         ('Yoga nocturno', 25000, 'monthly', None))

    def test_schedule_adds_several_weekdays_without_duplicates(self):
        database = ServiceDB()
        app = app_for('views/servicios.py', database).run()
        app.segmented_control(key='services_section').set_value('Horarios').run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == 'Añadir horarios').click().run()
        self.assertFalse(app.exception)
        table, mode, rows, options = database.writes[-1]
        self.assertEqual((table, mode, options['ignore_duplicates']), ('activity_sessions', 'upsert', True))
        self.assertEqual(len(rows), 4)

    def test_manual_enrollment_section_renders(self):
        app = app_for('views/servicios.py', ServiceDB()).run()
        app.segmented_control(key='services_section').set_value('Inscribir manualmente').run()
        self.assertFalse(app.exception)


class ServicePaymentsTests(unittest.TestCase):
    def test_sheet_offers_openbox_and_services(self):
        app = app_for('views/planes_pagos.py', ServiceDB()).run()
        self.assertFalse(app.exception)
        control = app.segmented_control(key='payments_scope')
        self.assertEqual(list(control.options), ['Todo', 'OpenBox', 'Box', 'Yoga'])
        text = ' '.join(m.value for m in app.markdown)
        # Todo: el por cobrar incluye lo que deben los servicios (Pedro, clase de Yoga de hoy si ya pasó).
        self.assertIn('Por cobrar por actividad', text)
        self.assertIn('Personas con deuda', text)

    def test_choosing_a_service_scopes_indicators_and_hides_plans(self):
        app = app_for('views/planes_pagos.py', ServiceDB()).run()
        app.segmented_control(key='payments_scope').set_value('box').run()
        self.assertFalse(app.exception)
        text = ' '.join(m.value for m in app.markdown)
        self.assertIn('Box', text)
        self.assertNotIn('Planes', list(app.segmented_control(key='payments_section').options))
        app.segmented_control(key='payments_section').set_value('Por cobrar').run()
        self.assertFalse(app.exception)

    def test_per_class_service_lists_enrollments(self):
        app = app_for('views/planes_pagos.py', ServiceDB()).run()
        app.segmented_control(key='payments_scope').set_value('yoga').run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe), 0)
        self.assertTrue(any('Cada columna es una clase del mes' in c.value for c in app.caption))


def checkout_app():
    import streamlit as st
    from lib.service_billing import monthly_rows
    from lib.service_sheet import service_checkout
    service = dict(id='box', name='Box', price=20000, price_external=30000, billing_mode='monthly', activity_id='act-box')
    enrollment = dict(id='e', student_id='juan', external_name=None, status='enrolled', students=dict(full_name='Juan Pérez'),
                      activity_sessions=dict(starts_at='2026-03-02T22:00:00+00:00'))
    cell = monthly_rows(service, [enrollment], [], [], 2026)[0]['cells'][2]
    service_checkout(service, [cell], 'request-1')


class ServiceCheckoutTests(unittest.TestCase):
    def test_requires_method_and_sends_batch(self):
        database = ServiceDB()
        app = AppTest.from_function(checkout_app, default_timeout=15)
        app.session_state['sb'] = database
        app.session_state['profile'] = ADMIN
        app.run()
        confirm = next(b for b in app.button if b.label.startswith('Confirmar'))
        confirm.click().run()
        self.assertTrue(any('forma de pago' in e.value for e in app.error))
        self.assertEqual(database.calls, [])
        app.selectbox[0].set_value('efectivo').run()
        next(b for b in app.button if b.label.startswith('Confirmar')).click().run()
        name, values = database.calls[-1]
        self.assertEqual(name, 'register_service_payment_batch')
        entry = values['p_entries'][0]
        self.assertEqual((entry['month'], entry['student_id'], entry['amount'], entry['method']), ('2026-03-01', 'juan', 20000, 'efectivo'))


if __name__ == '__main__':
    unittest.main()


class MissingMigrationTests(unittest.TestCase):
    def test_page_finishes_and_removes_loading_layer_without_migration(self):
        from postgrest.exceptions import APIError
        database = ServiceDB()
        original = database.table
        def table(name):
            if name == 'extra_services':
                raise APIError({'code': '42703', 'message': 'column extra_services.activity_id does not exist'})
            return original(name)
        database.table = table
        app = AppTest.from_file(str(ROOT / 'app.py'), default_timeout=20)
        app.session_state['sb'] = database
        app.session_state['profile'] = ADMIN
        app.run()
        app.switch_page('views/servicios.py').run()
        self.assertFalse(app.exception)
        self.assertTrue(any('Ejecuta' in c.value and '20261203' in c.value for c in app.caption))
        self.assertFalse(any('ht-loading" role=' in m.value for m in app.markdown))


def message_app():
    from lib.auth import db
    from lib.registration_ui import create_message
    create_message(db())


class MessageDateTests(unittest.TestCase):
    def test_service_offers_only_class_days_and_picks_the_nearest(self):
        from datetime import timedelta
        database = ServiceDB()
        later = today_cl() + timedelta(days=7)
        database.rows['activity_sessions'].append(dict(id='s-box-2', activity_id='act-box', starts_at=f'{later}T19:00:00-03:00',
            duration_minutes=60, capacity=10, teacher_id=None, status='scheduled', activities=dict(name='Box'), profiles=None))
        app = AppTest.from_function(message_app, default_timeout=15)
        app.session_state['sb'] = database
        app.session_state['profile'] = ADMIN
        app.run()
        app.selectbox(key='message_activity').set_value(next(o for o in app.selectbox(key='message_activity').options if o.startswith('Box'))).run()
        self.assertFalse(app.exception)
        # El calendario elige la clase más cercana y carga sus clases.
        self.assertTrue(any(m.key == f'message_classes_act-box_{today_cl()}' for m in app.multiselect))
        self.assertFalse(any(d.key == 'message_day' for d in app.date_input))

    def test_service_without_upcoming_classes_points_to_schedule(self):
        app = AppTest.from_function(message_app, default_timeout=15)
        app.session_state['sb'] = ServiceDB()
        app.session_state['profile'] = ADMIN
        app.run()
        app.selectbox(key='message_activity').set_value(next(o for o in app.selectbox(key='message_activity').options if o.startswith('Yoga'))).run()
        self.assertFalse(app.exception)
        self.assertTrue(any('no tiene clases próximas' in i.value for i in app.info))

    def test_openbox_offers_only_block_days_and_defaults_to_next_class_day(self):
        from datetime import timedelta
        database = ServiceDB()
        database.rows['blocks'] = [dict(id='b1', name='A', weekdays=[1, 2, 3, 4, 5, 6], start_time='08:00:00', end_time='09:00:00',
                                        capacity=12, teacher_id=None, active=True),
                                   dict(id='b2', name='B', weekdays=[1, 3, 5], start_time='19:00:00', end_time='20:00:00',
                                        capacity=12, teacher_id=None, active=True)]
        days = [today_cl() + timedelta(days=i) for i in range(28)]
        expected = next(d for d in days if d > today_cl() and d.isoweekday() != 7)
        database.rows['block_sessions'] = [dict(id='bs', block_id='b1', session_date=str(expected), capacity=12, status='scheduled',
                                                blocks=dict(name='A', start_time='08:00:00', end_time='09:00:00', active=True))]
        app = AppTest.from_function(message_app, default_timeout=15)
        app.session_state['sb'] = database
        app.session_state['profile'] = ADMIN
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any(m.key == f'message_blocks_{expected}' for m in app.multiselect))
        # El bloque B de ese día se crea si falta (por ejemplo, cuando solo existía el de una reserva reagendada).
        created = [w for w in database.writes if w[0] == 'block_sessions' and w[1] == 'insert']
        self.assertEqual([w[2]['block_id'] for w in created], ['b2'] if expected.isoweekday() in (1, 3, 5) else [])
