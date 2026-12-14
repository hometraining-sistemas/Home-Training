import unittest
from datetime import date, datetime, time
from io import BytesIO

from openpyxl import load_workbook
from streamlit.testing.v1 import AppTest

from lib.excel_export import excel_book, local_datetime, coerce_rows
from tests.test_service_views import ServiceDB, ADMIN, ROOT


class ExcelFormatTests(unittest.TestCase):
    def test_utc_text_becomes_chile_time_without_zone(self):
        self.assertEqual(local_datetime('2026-12-03T22:15:30.123+00:00'), datetime(2026, 12, 3, 19, 15, 30))
        self.assertEqual(local_datetime('2026-07-01T02:00:00Z'), datetime(2026, 6, 30, 22, 0))  # invierno: UTC-4

    def test_book_has_spanish_headers_real_dates_money_and_filters(self):
        data = excel_book({'Pagos': [{'Fecha de pago': datetime(2026, 12, 3, 19, 15), 'Mes que paga': date(2026, 12, 1),
                                      'Hora': time(8, 0), 'Monto': 35000, 'Estado': 'Pagado'}],
                           'Vacía': []})
        wb = load_workbook(BytesIO(data))
        ws = wb['Pagos']
        self.assertEqual([c.value for c in ws[1]], ['Fecha de pago', 'Mes que paga', 'Hora', 'Monto', 'Estado'])
        self.assertTrue(ws['A1'].font.bold)
        self.assertEqual(ws['A2'].number_format, 'DD-MM-YYYY HH:MM')
        self.assertEqual(ws['B2'].number_format, 'DD-MM-YYYY')
        self.assertEqual(ws['C2'].number_format, 'HH:MM')
        self.assertEqual(ws['D2'].number_format, '"$"#,##0')
        self.assertIsInstance(ws['A2'].value, datetime)
        self.assertEqual(ws.freeze_panes, 'A2')
        self.assertTrue(ws.auto_filter.ref)
        self.assertEqual(wb['Vacía']['A2'].value, 'No hay registros con estos filtros.')

    def test_display_text_is_converted_but_labels_are_kept(self):
        rows = coerce_rows([{'Fecha': '2026-12-03', 'Hora': '19:00', 'Último': '03/12/2026 19:05'},
                            {'Fecha': '2026-12-04', 'Hora': '08:00', 'Último': 'Sin registro'}],
                           date_cols=('Fecha',), time_cols=('Hora',), datetime_cols=('Último',))
        self.assertEqual(rows[0], {'Fecha': date(2026, 12, 3), 'Hora': time(19, 0), 'Último': datetime(2026, 12, 3, 19, 5)})
        self.assertEqual(rows[1]['Último'], 'Sin registro')


class ExportDataTests(unittest.TestCase):
    def test_payments_are_readable_and_include_services(self):
        from lib.export_data import payments
        db = ServiceDB()
        db.rows['payments'] = [
            dict(id='p1', student_id='juan', student_plan_id='sp', service_participant_id=None, amount=35000, status='paid', method='transferencia',
                 paid_at='2026-12-03T22:00:00+00:00', created_at='2026-12-03T22:00:00+00:00', void_reason=None, billing_month='2026-12-01',
                 students=dict(id='juan', full_name='Juan Pérez', nickname='Juan'), student_plans=dict(plan_name='12 sesiones'), service_participants=None),
            dict(id='p2', student_id=None, student_plan_id=None, service_participant_id='sp2', amount=8000, status='pending', method=None,
                 paid_at=None, created_at='2026-12-02T15:00:00+00:00', void_reason=None, billing_month=None, students=None, student_plans=None,
                 service_participants=dict(id='sp2', service_id='yoga', external_name='Pedro', students=None, extra_services=dict(name='Yoga')))]
        rows = payments(db, date(2026, 12, 1), date(2026, 12, 31))
        self.assertEqual([r['Persona'] for r in rows], ['Pedro', 'Juan Pérez'])
        pedro, juan = rows
        self.assertEqual((pedro['Tipo'], pedro['Concepto'], pedro['Estado'], pedro['Fecha de pago']), ('Servicio extra', 'Yoga', 'Pendiente', None))
        self.assertEqual((juan['Forma de pago'], juan['Estado'], juan['Monto']), ('Transferencia', 'Pagado', 35000))
        self.assertEqual(juan['Fecha de pago'], datetime(2026, 12, 3, 19, 0))
        self.assertEqual(juan['Mes que paga'], date(2026, 12, 1))

    def test_reads_past_the_1000_row_page(self):
        from lib.export_data import team
        db = ServiceDB()
        db.rows['profiles'] = [dict(id=f'p{i}', full_name=f'Persona {i:04d}', role='teacher', active=True, created_at='2026-01-01T12:00:00Z') for i in range(1205)]
        rows = team(db)
        self.assertEqual(len(rows), 1205)
        self.assertEqual(rows[0]['Rol'], 'Profesor')


class ExportPageTests(unittest.TestCase):
    def test_full_workbook_has_every_sheet(self):
        from lib.export_data import DATASETS
        db = ServiceDB()
        db.rows.setdefault('attendance', [])
        db.rows.setdefault('enrollments', [])
        db.rows.setdefault('activity_attendance', [])
        db.rows.setdefault('personal_sessions', [])
        db.rows['blocks'] = [dict(name='A', weekdays=[1, 3], start_time='08:00:00', end_time='09:00:00', capacity=12, teacher_id=None, active=True)]
        app = AppTest.from_file(str(ROOT / 'views/exportar.py'), default_timeout=20)
        app.session_state['sb'] = db
        app.session_state['profile'] = ADMIN
        app.run()
        self.assertFalse(app.exception)
        next(b for b in app.button if b.label == 'Preparar archivo').click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertIn(('log_export', {'p_dataset': 'Todo (libro completo)'}), db.calls)
        caption = ' '.join(c.value for c in app.caption)
        for name in DATASETS:
            self.assertIn(name + ':', caption)

    def test_unlimited_plans_do_not_break_the_full_workbook(self):
        from lib.export_data import student_plans, students, plan_catalog
        db = ServiceDB()
        full = dict(student_id='juan', plan_name='Full', open_box_total=None, open_box_used=4, personal_total=0, personal_used=0,
                    starts_on='2026-12-01', expires_on='2026-12-30', status='active', created_at='2026-12-01T12:00:00Z',
                    students=dict(full_name='Juan Pérez', nickname='Juan'))
        db.rows['student_plans'] = [full]
        db.rows['students'] = [dict(id='juan', full_name='Juan Pérez', nickname='Juan', active=True, incomplete=False,
                                    created_via='manual', created_at='2026-11-01T12:00:00Z')]
        db.rows['plans'] = [dict(name='Full', open_box_classes=None, personal_classes=0, validity_days=30, price=69000, active=True)]
        self.assertEqual(student_plans(db, date(2026, 12, 1), date(2026, 12, 31))[0]['OpenBox restantes'], 'Ilimitadas')
        self.assertEqual(students(db)[0]['Clases OpenBox restantes'], 'Ilimitadas')
        self.assertEqual(plan_catalog(db)[0]['Clases OpenBox'], 'Ilimitadas')

    def test_one_failing_sheet_does_not_block_the_rest(self):
        import lib.export_data as data
        db = ServiceDB()
        db.rows.setdefault('attendance', []); db.rows.setdefault('enrollments', [])
        db.rows.setdefault('activity_attendance', []); db.rows.setdefault('personal_sessions', [])
        db.rows['blocks'] = [dict(name='A', weekdays=[1], start_time='08:00:00', end_time='09:00:00', capacity=12, teacher_id=None, active=True)]
        app = AppTest.from_file(str(ROOT / 'views/exportar.py'), default_timeout=20)
        app.session_state['sb'] = db
        app.session_state['profile'] = ADMIN
        original = data.DATASETS['Pagos']
        data.DATASETS['Pagos'] = (lambda *a, **k: 1 / 0, True)
        try:
            app.run()
            next(b for b in app.button if b.label == 'Preparar archivo').click().run()
        finally:
            data.DATASETS['Pagos'] = original
        self.assertFalse(app.exception)
        self.assertIn('Pagos', app.warning[0].value)
        self.assertTrue(any(b.label == 'Descargar Excel' for b in app.get('download_button')))


if __name__ == '__main__':
    unittest.main()


class ExportColumnsTests(unittest.TestCase):
    def test_plan_catalog_has_every_plan_field(self):
        from lib.export_data import plan_catalog
        from tests.memory_db import DB
        db = DB(dict(plans=[dict(name='Estudiante', category='open_box', price=29000, months=1, validity_days=30, open_box_classes=None,
                                 personal_classes=0, recovery_sessions=2, weekly_limit=3, max_age=22, allowed_blocks=['A', 'B'],
                                 group_size=None, time_slot='no_peak', notes='Con carné', active=True)]))
        row = plan_catalog(db)[0]
        self.assertEqual((row['Tipo'], row['Clases OpenBox'], row['Sesiones de Recovery'], row['Clases por semana'], row['Edad máxima'],
                          row['Bloques permitidos'], row['Horario'], row['Notas']),
                         ('OpenBox', 'Ilimitadas', 2, 3, 22, 'A, B', 'No peak', 'Con carné'))

    def test_students_with_contact_include_birth_date(self):
        from lib.export_data import students
        from tests.memory_db import DB
        db = DB(dict(student_plans=[], students=[dict(id='a', full_name='Ana', nickname='Ana', active=True, incomplete=False, created_via='manual',
                                                       created_at='2026-11-01T12:00:00Z',
                                                       student_contacts=dict(phone='1', email='a@b.test', birth_date='2004-05-06'))]))
        self.assertEqual(students(db, contacts=True)[0]['Fecha de nacimiento'], date(2004, 5, 6))
        self.assertNotIn('Fecha de nacimiento', students(db)[0])

    def test_students_export_without_birth_date_migration(self):
        from lib.export_data import students
        from tests.memory_db import DB

        class OldSchema(DB):
            def table(self, name):
                query = super().table(name)
                select = query.select

                def checked(fields='*', **kw):
                    if 'birth_date' in fields:
                        raise RuntimeError('column student_contacts.birth_date does not exist')
                    return select(fields, **kw)
                query.select = checked
                return query
        db = OldSchema(dict(student_plans=[], students=[dict(id='a', full_name='Ana', nickname='Ana', active=True, incomplete=False,
                                                              created_via='manual', created_at='2026-11-01T12:00:00Z',
                                                              student_contacts=dict(phone='1', email='a@b.test'))]))
        row = students(db, contacts=True)[0]
        self.assertEqual((row['Teléfono'], row['Fecha de nacimiento']), ('1', None))
