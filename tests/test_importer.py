import unittest
from datetime import date, datetime, time, timedelta
from io import BytesIO
from types import SimpleNamespace

from openpyxl import load_workbook

from lib import importer
from lib.importer import Context, RowError, read_book, review, run, template, to_date, to_int, to_time, weekdays
from tests.memory_db import DB

TODAY = date(2026, 12, 13)


def base_rows():
    return {
        'students': [dict(id='s1', full_name='Valentina Muñoz', nickname='Vale M.', active=True),
                     dict(id='s2', full_name='Tomás Díaz', nickname='Tomi', active=True)],
        'plans': [dict(id='p1', name='OpenBox 12 clases', category='open_box', price=45000, validity_days=30, months=1,
                       open_box_classes=12, personal_classes=0, recovery_sessions=0, active=True)],
        'blocks': [dict(id='b1', name='MAÑANA', weekdays=[1, 2, 3, 4, 5], start_time='09:00:00', end_time='10:00:00',
                        capacity=12, teacher_id='t1', active=True)],
        'profiles': [dict(id='t1', full_name='Camila Rojas', role='teacher', active=True)],
        'extra_services': [dict(id='sv1', name='Yoga', price=25000, price_external=30000, billing_mode='monthly', active=True, activity_id='a1')],
        'student_plans': [dict(id='sp1', student_id='s1', plan_id='p1', starts_on='2026-12-01', expires_on='2026-12-31', status='active')],
        'activity_sessions': [], 'personal_sessions': [], 'enrollments': [], 'block_sessions': [],
    }


class FakeDB(DB):
    def rpc_result(self, name, values):
        if name == 'assign_plan_and_payment':
            sp = dict(id='sp-new', student_id=values['p_student_id'], plan_id=values['p_plan_id'], starts_on=values['p_starts_on'])
            self.rows.setdefault('student_plans', []).append(sp)
            return {'student_plan': sp, 'payment': {'id': 'pay-new'}, 'already_saved': False}
        return None


def fill(data, sheet, rows):
    wb = load_workbook(BytesIO(data))
    ws = wb[sheet]
    headers = [str(c.value).replace(' *', '') for c in ws[1]]
    for r, row in enumerate(rows, start=2):
        for col, value in row.items():
            ws.cell(row=r, column=headers.index(col) + 1, value=value)
    out = BytesIO()
    wb.save(out)
    return out.getvalue()


class ParsingTests(unittest.TestCase):
    def test_dates_accept_excel_and_text_formats(self):
        self.assertEqual(to_date('15/03/2026', 'la fecha'), date(2026, 3, 15))
        self.assertEqual(to_date('15-03-2026', 'la fecha'), date(2026, 3, 15))
        self.assertEqual(to_date(datetime(2026, 3, 15, 0, 0), 'la fecha'), date(2026, 3, 15))
        self.assertEqual(to_date(46096, 'la fecha'), date(2026, 3, 15))
        with self.assertRaises(RowError):
            to_date('31/02/2026', 'la fecha')

    def test_times_accept_several_spellings(self):
        self.assertEqual(to_time('18:30', 'la hora'), time(18, 30))
        self.assertEqual(to_time('9', 'la hora'), time(9, 0))
        self.assertEqual(to_time('9.15', 'la hora'), time(9, 15))
        self.assertEqual(to_time(0.75, 'la hora'), time(18, 0))
        with self.assertRaises(RowError):
            to_time('25:00', 'la hora')

    def test_weekdays_ranges_and_lists(self):
        self.assertEqual(weekdays('Lun a Vie'), [1, 2, 3, 4, 5])
        self.assertEqual(weekdays('Lun, Mié, Vie'), [1, 3, 5])
        self.assertEqual(weekdays('sábado y domingo'), [6, 7])
        self.assertEqual(weekdays('Vie-Lun'), [1, 5, 6, 7])
        with self.assertRaises(RowError):
            weekdays('fines de semana')

    def test_amounts_ignore_thousand_separators(self):
        self.assertEqual(to_int('$45.000', 'el monto'), 45000)
        self.assertEqual(to_int(None, 'el monto', 0, 7), 7)
        with self.assertRaises(RowError):
            to_int('-3', 'los cupos', 1)


class TemplateTests(unittest.TestCase):
    def test_template_has_every_sheet_with_lists_and_required_marks(self):
        ctx = Context(DB(base_rows()), today=TODAY)
        wb = load_workbook(BytesIO(template(importer.reference_lists(ctx))))
        self.assertEqual(wb.sheetnames[0], 'Instrucciones')
        self.assertEqual(wb.sheetnames[-1], 'Listas')
        for sheet in importer.SHEETS:
            self.assertIn(sheet.name, wb.sheetnames)
            headers = [c.value for c in wb[sheet.name][1]]
            self.assertEqual([h.replace(' *', '') for h in headers], [c.header for c in sheet.cols])
            self.assertTrue(all(h.endswith(' *') == c.required for h, c in zip(headers, sheet.cols)))
        self.assertIn('Vale M.', [c.value for c in wb['Listas']['A']])
        self.assertTrue(wb['Planes y pagos'].data_validations.dataValidation)

    def test_single_sheet_template(self):
        wb = load_workbook(BytesIO(template({}, ['Alumnos'])))
        self.assertEqual(wb.sheetnames, ['Instrucciones', 'Alumnos', 'Listas'])


class ReviewTests(unittest.TestCase):
    def review(self, sheets):
        data = template({}, list(sheets))
        for name, rows in sheets.items():
            data = fill(data, name, rows)
        db = FakeDB(base_rows())
        ctx = Context(db, me='admin', today=TODAY)
        return db, ctx, review(ctx, read_book(data))

    def test_new_student_can_get_a_plan_in_the_same_file(self):
        _, _, report = self.review({
            'Alumnos': [{'Nombre completo': 'Rocío Paredes', 'Apodo': 'Rocío P.', 'Correo': 'rocio@correo.cl'},
                        {'Nombre completo': 'Valentina Muñoz', 'Apodo': 'Vale M.'}],
            'Planes y pagos': [{'Alumno': 'Rocío P.', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '01/12/2026',
                                'Estado del pago': 'Pagado', 'Medio de pago': 'Transferencia'}],
        })
        self.assertEqual([r.status for r in report['Alumnos']], ['ok', 'skip'])
        self.assertEqual(report['Planes y pagos'][0].status, 'ok')
        self.assertEqual(report['Planes y pagos'][0].record['amount'], 45000)

    def test_errors_explain_what_to_fix(self):
        _, _, report = self.review({
            'Alumnos': [{'Nombre completo': 'Ana Pérez', 'Apodo': 'Tomi'},
                        {'Nombre completo': 'Luis Soto', 'Apodo': 'Lucho', 'Correo': 'sin-arroba'},
                        {'Nombre completo': 'Luis Soto', 'Apodo': 'Lucho'}],
            'Planes y pagos': [{'Alumno': 'Nadie', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '01/12/2026', 'Estado del pago': 'Pendiente'},
                               {'Alumno': 'Tomi', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '01/12/2026', 'Estado del pago': 'Pagado'},
                               {'Alumno': 'Tomi', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '05/12/2026', 'Estado del pago': 'Pagado',
                                'Medio de pago': 'Efectivo', 'Fecha del pago': '20/12/2026'}],
        })
        alumnos = report['Alumnos']
        self.assertIn('ya lo usa Tomás Díaz', alumnos[0].message)
        self.assertIn('no parece válido', alumnos[1].message)
        self.assertEqual(alumnos[2].status, 'ok')
        planes = report['Planes y pagos']
        self.assertIn('No encontré al alumno «Nadie»', planes[0].message)
        self.assertIn('medio de pago', planes[1].message)
        self.assertIn('futuro', planes[2].message)

    def test_existing_student_plan_is_skipped(self):
        _, _, report = self.review({'Planes y pagos': [{'Alumno': 'Vale M.', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '01/12/2026',
                                                        'Estado del pago': 'Pendiente'}]})
        self.assertEqual(report['Planes y pagos'][0].status, 'skip')

    def test_openbox_checks_block_days_and_warns_without_plan(self):
        _, _, report = self.review({'Asistencia OpenBox': [
            {'Fecha': '13/12/2026', 'Bloque': 'Mañana', 'Alumno': 'Vale M.', 'Asistencia': 'Asistió'},   # domingo
            {'Fecha': '11/12/2026', 'Bloque': 'MAÑANA', 'Alumno': 'Tomi', 'Asistencia': 'Asistió'},
            {'Fecha': '11/12/2026', 'Bloque': 'MAÑANA', 'Alumno': 'Vale M.', 'Asistencia': 'Talvez'}]})
        rows = report['Asistencia OpenBox']
        self.assertIn('no tiene clases los domingos', rows[0].message)
        self.assertEqual(rows[1].status, 'ok')
        self.assertIn('Clases por regularizar', rows[1].message)
        self.assertIn('no es válido', rows[2].message)

    def test_plan_with_new_block_in_same_file(self):
        _, _, report = self.review({
            'Horarios OpenBox': [{'Nombre del bloque': 'Noche', 'Días': 'Lun a Jue', 'Desde': '19:30', 'Hasta': '20:30', 'Profesor': 'Camila Rojas'}],
            'Planes': [{'Nombre': 'Solo noche', 'Tipo': 'OpenBox', 'Precio': '30000', 'Clases OpenBox': '8', 'Bloques permitidos': 'Noche'},
                       {'Nombre': 'Full', 'Tipo': 'OpenBox', 'Precio': '60000', 'Clases OpenBox': 'Ilimitadas'}]})
        self.assertEqual(report['Horarios OpenBox'][0].record['weekdays'], [1, 2, 3, 4])
        self.assertEqual([r.status for r in report['Planes']], ['ok', 'ok'])
        self.assertEqual(report['Planes'][0].record['allowed_blocks'], ['NOCHE'])
        self.assertIsNone(report['Planes'][1].record['open_box_classes'])

    def test_missing_required_column_is_reported(self):
        from openpyxl import Workbook
        wb = Workbook()
        wb.active.title = 'Alumnos'
        wb.active.append(['Apodo', 'Correo'])
        wb.active.append(['X', 'x@x.cl'])
        buf = BytesIO()
        wb.save(buf)
        with self.assertRaisesRegex(ValueError, 'Nombre completo'):
            read_book(buf.getvalue())


class RunTests(unittest.TestCase):
    def test_saves_in_order_and_resolves_new_ids(self):
        data = fill(template({}, ['Alumnos', 'Planes y pagos']), 'Alumnos',
                    [{'Nombre completo': 'Rocío Paredes', 'Apodo': 'Rocío P.', 'Teléfono': '+56 9 1111 2222', 'Fecha de nacimiento': '02/05/2000'}])
        data = fill(data, 'Planes y pagos', [{'Alumno': 'Rocío P.', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '01/12/2026',
                                              'Estado del pago': 'Pagado', 'Medio de pago': 'Débito', 'Clases OpenBox ya usadas': 4}])
        db = FakeDB(base_rows())
        ctx = Context(db, me='admin', today=TODAY)
        report = review(ctx, read_book(data))
        done = run(Context(db, me='admin', today=TODAY), report)
        self.assertEqual([r.status for r in done], ['saved', 'saved'])
        new = next(s for s in db.rows['students'] if s['nickname'] == 'Rocío P.')
        self.assertEqual(new['created_by'], 'admin')
        contact = db.rows['student_contacts'][0]
        self.assertEqual((contact['student_id'], contact['phone'], contact['birth_date']), (new['id'], '+56 9 1111 2222', '2000-05-02'))
        name, args = db.calls[0]
        self.assertEqual(name, 'assign_plan_and_payment')
        self.assertEqual((args['p_student_id'], args['p_method'], args['p_paid_on'], args['p_amount']), (new['id'], 'debito', '2026-12-01', 45000))
        self.assertTrue(any(t == 'student_plans' and m[0] == 'update' and m[1] == {'open_box_used': 4} for t, m, _ in db.writes))

    def test_openbox_attendance_enrolls_then_marks(self):
        rows = base_rows()
        rows['block_sessions'] = [dict(id='bs1', block_id='b1', session_date='2026-12-11', capacity=12, status='scheduled',
                                       blocks=dict(name='MAÑANA', start_time='09:00', end_time='10:00', active=True))]
        db = FakeDB(rows)
        data = fill(template({}, ['Asistencia OpenBox']), 'Asistencia OpenBox',
                    [{'Fecha': '11/12/2026', 'Bloque': 'MAÑANA', 'Alumno': 'Vale M.', 'Asistencia': 'No asistió'}])
        report = review(Context(db, today=TODAY), read_book(data))
        done = run(Context(db, me='admin', today=TODAY), report)
        self.assertEqual(done[0].status, 'saved', done[0].message)
        enrollment = db.rows['enrollments'][0]
        self.assertEqual((enrollment['block_session_id'], enrollment['student_id'], enrollment['source']), ('bs1', 's1', 'manual'))
        self.assertEqual(db.calls[-1], ('save_class_attendance', dict(p_kind='open_box', p_session_id='bs1', p_marks=[{'id': 's1', 'status': 'absent'}])))

    def test_failed_row_does_not_stop_the_rest(self):
        class Broken(FakeDB):
            def rpc(self, n, v):
                raise RuntimeError('Selecciona la forma de pago')
        db = Broken(base_rows())
        data = fill(template({}, ['Alumnos', 'Planes y pagos']), 'Alumnos', [{'Nombre completo': 'Ana Ruiz', 'Apodo': 'Ana'}])
        data = fill(data, 'Planes y pagos', [{'Alumno': 'Tomi', 'Plan': 'OpenBox 12 clases', 'Fecha de inicio': '05/12/2026', 'Estado del pago': 'Pendiente'}])
        done = run(Context(db, today=TODAY), review(Context(db, today=TODAY), read_book(data)))
        self.assertEqual([r.status for r in done], ['saved', 'failed'])
        self.assertEqual(done[1].message, 'Selecciona la forma de pago')


if __name__ == '__main__':
    unittest.main()
