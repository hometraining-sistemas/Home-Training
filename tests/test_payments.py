import copy
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from streamlit.testing.v1 import AppTest

from lib.payments import period_bounds, movement_date, annual_summary, party, plan_state, create_plan_payment, settle, matches
from lib.utils import TZ, today_cl

ROOT = Path(__file__).resolve().parents[1]


def payment(pid, student='juan', amount=57000, status='paid', created=None, paid=None):
    day = today_cl()
    return dict(id=pid, student_id=student, student_plan_id='plan-assignment', service_participant_id=None,
        amount=amount, status=status, method='efectivo' if status == 'paid' else None,
        created_at=created or f'{day}T10:00:00-03:00', paid_at=paid or (f'{day}T11:00:00-03:00' if status == 'paid' else None),
        void_reason='Registro corregido' if status == 'void' else None,
        students=dict(id=student, full_name='Juan Pérez' if student == 'juan' else 'Ana López', nickname='Juan' if student == 'juan' else 'Ana'),
        student_plans=dict(id='plan-assignment', plan_name='12 sesiones', starts_on=str(day), expires_on=str(day + timedelta(days=30)), status='active'), service_participants=None)


class Query:
    def __init__(self, database, table):
        self.database, self.table = database, table
        self.filters, self.orders = [], []
        self.first, self.last, self.limit_value, self.single, self.count = 0, None, None, False, False

    def select(self, cols='*', count=None):
        self.count = bool(count)
        return self

    def eq(self, field, value):
        self.filters.append(lambda row: row.get(field) == value)
        return self

    def in_(self, field, values):
        self.filters.append(lambda row: row.get(field) in values)
        return self

    def gte(self, field, value):
        self.filters.append(lambda row: str(row[field]) >= str(value))
        return self

    def lte(self, field, value):
        self.filters.append(lambda row: str(row[field]) <= str(value))
        return self

    def or_(self, expression):
        import re
        start = datetime.fromisoformat(re.search(r'paid_at.gte.([^,]+)', expression)[1])
        end = datetime.fromisoformat(re.search(r'paid_at.lt.([^,)]+)', expression)[1])
        def within(row):
            value = datetime.fromisoformat(row.get('paid_at') or row['created_at'])
            return start <= value < end
        self.filters.append(within)
        return self

    def order(self, field, desc=False, **kwargs):
        self.orders.append((field, desc))
        return self

    def range(self, first, last):
        self.first, self.last = first, last
        return self

    def limit(self, count):
        self.limit_value = count
        return self

    def maybe_single(self):
        self.single = True
        return self

    def execute(self):
        self.database.queries.append(self.table)
        rows = [row for row in self.database.rows.get(self.table, []) if all(f(row) for f in self.filters)]
        count = len(rows)
        for field, desc in reversed(self.orders):
            rows.sort(key=lambda row: row.get(field) or '', reverse=desc)
        rows = rows[self.first:self.last + 1 if self.last is not None else None]
        if self.limit_value is not None:
            rows = rows[:self.limit_value]
        return SimpleNamespace(data=(rows[0] if rows else None) if self.single else rows, count=count if self.count else None)


class PaymentDB:
    def __init__(self):
        today = today_cl()
        self.queries, self.calls = [], []
        self.rows = dict(student_billing=[dict(student_id='juan',plan_id='plan',amount=57000)], payments=[payment('paid'), payment('pending', amount=15000, status='pending')],
            students=[dict(id='juan', full_name='Juan Pérez', nickname='Juan', active=True), dict(id='ana', full_name='Ana López', nickname='Ana', active=True)],
            plans=[dict(id='plan', name='12 sesiones', category='open_box', months=1, price=57000, validity_days=30,
                        active=True, notes='', open_box_classes=12, personal_classes=0, recovery_sessions=0)],
            student_plans=[dict(id='plan-assignment', student_id='juan', plan_id='plan', plan_name='12 sesiones', open_box_total=12,
                open_box_used=2, personal_total=0, personal_used=0, starts_on=str(today), expires_on=str(today + timedelta(days=5)),
                status='active', students=dict(full_name='Juan Pérez', nickname='Juan'))])

    def table(self, name):
        return Query(self, name)

    def rpc(self, name, values):
        self.calls.append((name, values))
        if name == 'settle_payment':
            row = next(p for p in self.rows['payments'] if p['id'] == values['p_payment_id'])
            previous = row['status'] == 'paid'
            row.update(status='paid', method=values['p_method'], paid_at=values['p_paid_on'] + 'T12:00:00-03:00')
            result = dict(payment=row, already_paid=previous)
        elif name == 'assign_plan_and_payment':
            plan = {**self.rows['student_plans'][0], 'id': 'new-plan', 'student_id': values['p_student_id'], 'starts_on': values['p_starts_on'],
                    'expires_on': str(date.fromisoformat(values['p_starts_on']) + timedelta(days=values['p_validity_days'])),
                    'students': next(student for student in self.rows['students'] if student['id'] == values['p_student_id'])}
            self.rows['student_plans'].append(plan)
            row = payment('new-payment', student=values['p_student_id'], amount=values['p_amount'], status=values['p_status'])
            self.rows['payments'].append(row)
            result = dict(student_plan=plan, payment=row)
        elif name == 'void_payment':
            row = next(p for p in self.rows['payments'] if p['id'] == values['p_payment_id'])
            row.update(status='void', void_reason=values['p_reason'])
            result = dict(payment=row, already_void=False)
        else:
            raise AssertionError(name)
        return SimpleNamespace(execute=lambda: SimpleNamespace(data=result))


class PaymentModelTests(unittest.TestCase):
    def test_year_and_month_boundaries_use_chile_time(self):
        start, end = period_bounds(2026, 1)
        self.assertEqual(start.isoformat(), '2026-01-01T00:00:00-03:00')
        self.assertEqual(end.month, 2)
        self.assertEqual(movement_date(dict(paid_at='2026-01-01T01:00:00+00:00')), date(2025, 12, 31))
        self.assertEqual(period_bounds(2026, 12)[1].year, 2027)

    def test_paid_and_pending_same_month_are_both_retained(self):
        paid = payment('a', paid='2026-11-05T10:00:00-03:00')
        pending = payment('b', amount=15000, status='pending', created='2026-11-05T10:00:00-03:00')
        rows = annual_summary([paid, pending, {**paid, 'id': 'void', 'status': 'void'}], 2026)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['months'][11]['paid_count'], 1)
        self.assertEqual(rows[0]['months'][11]['pending_count'], 1)
        self.assertEqual(rows[0]['paid'], 57000)
        self.assertEqual(rows[0]['pending'], 15000)

    def test_external_participants_are_not_merged_under_none(self):
        a = {**payment('a'), 'student_id': None, 'students': None, 'student_plan_id': None,
             'service_participant_id': 'external-a', 'service_participants': dict(id='external-a', external_name='Elena', students=None, extra_services=dict(name='Recovery'))}
        b = {**a, 'id': 'b', 'service_participant_id': 'external-b', 'service_participants': {**a['service_participants'], 'id': 'external-b', 'external_name': 'Pablo'}}
        rows = annual_summary([a, b], today_cl().year)
        self.assertEqual({row['name'] for row in rows}, {'Elena', 'Pablo'})
        self.assertNotEqual(party(a)['identity'], party(b)['identity'])

    def test_zero_amount_receipt_counts_as_a_record(self):
        row = annual_summary([payment('free', amount=0)], today_cl().year)[0]
        self.assertEqual(row['months'][today_cl().month]['paid_count'], 1)

    def test_future_and_expired_plans_are_not_called_current(self):
        plan = dict(status='active', starts_on='2026-12-01', expires_on='2026-12-31')
        self.assertEqual(plan_state(plan, date(2026, 11, 12)), 'Programado')
        self.assertEqual(plan_state(plan, date(2027, 1, 1)), 'Vencido')

    def test_search_handles_accents_and_concepts(self):
        self.assertTrue(matches(payment('p'), 'juan perez 12'))

    def test_plan_and_payment_use_one_rpc_and_pending_has_no_payment_method(self):
        sb = MagicMock()
        sb.rpc.return_value.execute.return_value.data = {'student_plan': {'id': 'p'}, 'payment': {'id': 'receipt'}}
        create_plan_payment(sb, 'student', 'plan', date(2026, 11, 12), 30, 57000, 'pending', 'efectivo', date(2026, 11, 12), 'request')
        sb.table.assert_not_called()
        self.assertEqual(sb.rpc.call_count, 1)
        self.assertIsNone(sb.rpc.call_args.args[1]['p_method'])
        self.assertIsNone(sb.rpc.call_args.args[1]['p_paid_on'])
        self.assertEqual(sb.rpc.call_args.args[1]['p_request_id'], 'request')


def register_test_app():
    from lib.payment_dialogs import register_dialog
    register_dialog('10000000-0000-0000-0000-000000000099')


class PaymentScreenTests(unittest.TestCase):
    def setUp(self):
        self.db = PaymentDB()
        self.app = AppTest.from_file(str(ROOT / 'views/planes_pagos.py'))
        self.app.session_state['sb'] = self.db
        self.app.session_state['profile'] = dict(id='admin', full_name='Admin', role='admin')

    def test_initial_page_opens_sheet_without_loading_history(self):
        # Abre en «Todo»: resumen por actividad, sin cargar historial ni planilla.
        self.app.run(timeout=15)
        self.assertFalse(self.app.exception)
        self.assertEqual(self.db.queries.count('payments'), 2)
        self.assertTrue(any('Por cobrar por actividad' in m.value for m in self.app.markdown))
        # Al elegir OpenBox se abre su planilla.
        self.app.segmented_control(key='payments_scope').set_value('open_box').run(timeout=15)
        self.assertFalse(self.app.exception)
        self.assertIn('student_billing', self.db.queries)
        self.assertTrue(any(n.label == 'Año de la planilla' for n in self.app.number_input))

    def test_annual_year_does_not_change_current_month_kpi(self):
        self.app.session_state['payments_section'] = 'Resumen anual'
        self.app.run()
        self.app.number_input(key='payments_annual_year').set_value(today_cl().year - 1).run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any('Cobrado este mes' in m.value and '$57.000' in m.value for m in self.app.markdown))

    def test_annulled_records_are_visible_in_history(self):
        self.db.rows['payments'].append(payment('annulled', status='void'))
        self.app.session_state['payments_section'] = 'Historial'
        self.app.run()
        self.app.pills(key='payments_history_status').set_value('Anulados').run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any('Anulado' in m.value for m in self.app.markdown))
        self.assertFalse(any(button.label == 'Cobrar' for button in self.app.button))

    def start_register_dialog(self):
        self.app = AppTest.from_function(register_test_app)
        self.app.session_state['sb'] = self.db
        self.app.session_state['profile'] = dict(id='admin', role='admin')
        self.app.run()

    def test_register_prefers_existing_debt_and_does_not_assign_another_plan(self):
        self.start_register_dialog()
        next(widget for widget in self.app.selectbox if widget.label == 'Alumno').select(self.db.rows['students'][0]).run()
        self.assertFalse(self.app.exception)
        self.assertTrue(any(button.label == 'Confirmar pago' for button in self.app.button))
        self.assertFalse(any(button.label == 'Guardar plan y pago' for button in self.app.button))
        next(widget for widget in self.app.selectbox if widget.label == 'Forma de pago').select('transferencia')
        next(button for button in self.app.button if button.label == 'Confirmar pago').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual([name for name, _ in self.db.calls], ['settle_payment'])
        self.assertEqual(len(self.db.rows['student_plans']), 1)

    def test_no_write_without_payment_method(self):
        self.start_register_dialog()
        next(widget for widget in self.app.selectbox if widget.label == 'Alumno').select(self.db.rows['students'][1]).run()
        next(button for button in self.app.button if button.label == 'Guardar plan y pago').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.db.calls, [])
        self.assertTrue(any('forma de pago' in error.value for error in self.app.error))

    def test_new_plan_is_saved_with_its_payment_in_one_operation(self):
        self.start_register_dialog()
        next(widget for widget in self.app.selectbox if widget.label == 'Alumno').select(self.db.rows['students'][1]).run()
        next(widget for widget in self.app.selectbox if widget.label == 'Forma de pago').select('efectivo')
        next(button for button in self.app.button if button.label == 'Guardar plan y pago').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual([name for name, _ in self.db.calls], ['assign_plan_and_payment'])
        self.assertEqual(len(self.db.rows['student_plans']), 2)
        self.assertEqual(self.db.calls[0][1]['p_request_id'], '10000000-0000-0000-0000-000000000099')

    def test_pending_plan_does_not_store_a_payment_method(self):
        self.start_register_dialog()
        next(widget for widget in self.app.selectbox if widget.label == 'Alumno').select(self.db.rows['students'][1]).run()
        group = next(widget for widget in self.app.button_group if widget.label == 'Estado del pago')
        group.set_value('Pendiente').run()
        self.assertFalse(any(widget.label == 'Forma de pago' for widget in self.app.selectbox))
        next(button for button in self.app.button if button.label == 'Guardar plan y pago').click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.db.calls[0][1]['p_status'], 'pending')
        self.assertIsNone(self.db.calls[0][1]['p_method'])

    def test_teacher_cannot_access_financial_data(self):
        self.app.session_state['profile'] = dict(id='teacher', role='teacher')
        self.app.run()
        self.assertEqual(self.db.queries, [])
        self.assertTrue(self.app.error)


if __name__ == '__main__':
    unittest.main()
