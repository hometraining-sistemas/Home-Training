import unittest
from datetime import date, time

from lib.activities import weekly_sessions
from lib.service_billing import monthly_rows, per_class_rows, batch_entry, price_for

BOX = dict(id='box', name='Box', price=20000, price_external=30000, billing_mode='monthly', activity_id='act-box')
YOGA = dict(id='yoga', name='Yoga', price=5000, price_external=None, billing_mode='per_class', activity_id='act-yoga')


def enrollment(eid, starts_at, student=None, external=None, status='enrolled'):
    return dict(id=eid, student_id=student, external_name=external, status=status,
                students=dict(full_name='Ana Pérez', nickname='Ani') if student else None,
                activity_sessions=dict(starts_at=starts_at))


class MonthlyTests(unittest.TestCase):
    def test_enrolled_people_appear_with_class_count_and_price(self):
        rows = monthly_rows(BOX, [enrollment('e1', '2026-03-02T22:00:00+00:00', student='ana'),
                                  enrollment('e2', '2026-03-09T22:00:00+00:00', student='ana'),
                                  enrollment('e3', '2026-03-09T22:00:00+00:00', external='Pedro')], [], [], 2026)
        self.assertEqual([r['name'] for r in rows], ['Ana Pérez', 'Pedro'])
        ana, pedro = rows
        march = ana['cells'][2]
        self.assertEqual((march['state'], march['classes'], march['amount'], march['selectable']), ('new', 2, 20000, True))
        self.assertEqual(pedro['cells'][2]['amount'], 30000)
        self.assertEqual(pedro['cells'][2]['external_name'], 'Pedro')
        self.assertIsNone(pedro['cells'][2]['student_id'])
        self.assertFalse(ana['editable'])

    def test_payments_mark_month_and_cancelled_enrollments_do_not_count(self):
        participants = [dict(id='p-ana', student_id='ana', external_name=None, students=dict(full_name='Ana Pérez'))]
        payments = [dict(id='pay', service_participant_id='p-ana', status='paid', amount=18000, billing_month='2026-03-01'),
                    dict(id='old', service_participant_id='p-ana', status='void', amount=1, billing_month='2026-04-01'),
                    dict(id='pend', service_participant_id='p-ana', status='pending', amount=20000, billing_month='2026-05-01')]
        rows = monthly_rows(BOX, [enrollment('e1', '2026-06-01T22:00:00+00:00', student='ana', status='cancelled')],
                            participants, payments, 2026)
        cells = rows[0]['cells']
        self.assertEqual((cells[2]['state'], cells[2]['amount'], cells[2]['selectable']), ('paid', 18000, False))
        self.assertEqual(cells[3]['state'], 'new')
        self.assertEqual((cells[4]['state'], cells[4]['payment_ids'], cells[4]['selectable']), ('pending', ['pend'], True))
        self.assertEqual(cells[5]['classes'], 0)

    def test_other_years_are_ignored(self):
        self.assertEqual(monthly_rows(BOX, [enrollment('e1', '2025-12-31T22:00:00+00:00', student='ana')], [], [], 2026), [])

    def test_local_chile_month_is_used(self):
        # 1 de abril 01:00 UTC es 31 de marzo en Chile.
        rows = monthly_rows(BOX, [enrollment('e1', '2026-04-01T01:00:00+00:00', student='ana')], [], [], 2026)
        self.assertEqual(rows[0]['cells'][2]['classes'], 1)

    def test_monthly_batch_entry(self):
        cell = monthly_rows(BOX, [enrollment('e1', '2026-03-02T22:00:00+00:00', external='Pedro')], [], [], 2026)[0]['cells'][2]
        entry = batch_entry(cell, BOX, 25000, 'efectivo', date(2026, 3, 5))
        self.assertEqual(entry, dict(service_id='box', amount=25000, expected_amount=30000, method='efectivo', paid_on='2026-03-05',
                                     payment_ids=[], month='2026-03-01', student_id=None, external_name='Pedro'))


class PerClassTests(unittest.TestCase):
    def test_each_enrollment_is_a_charge_and_external_falls_back_to_student_price(self):
        payments = [dict(id='pay', activity_enrollment_id='e1', status='paid', amount=5000)]
        rows = per_class_rows(YOGA, [enrollment('e2', '2026-03-09T22:00:00+00:00', external='Pedro'),
                                     enrollment('e1', '2026-03-02T22:00:00+00:00', student='ana'),
                                     enrollment('e3', '2026-04-02T22:00:00+00:00', student='ana')], payments, '2026-03')
        self.assertEqual([r['enrollment_id'] for r in rows], ['e1', 'e2'])
        self.assertEqual((rows[0]['state'], rows[0]['selectable']), ('paid', False))
        self.assertEqual((rows[1]['state'], rows[1]['amount'], rows[1]['kind']), ('new', 5000, 'Externo'))
        self.assertEqual(price_for(YOGA, False), 5000)

    def test_cancelled_without_payment_is_hidden_but_with_payment_is_kept(self):
        payments = [dict(id='p', activity_enrollment_id='e2', status='pending', amount=5000)]
        rows = per_class_rows(YOGA, [enrollment('e1', '2026-03-02T22:00:00+00:00', student='ana', status='cancelled'),
                                     enrollment('e2', '2026-03-03T22:00:00+00:00', student='ana', status='cancelled')], payments, '2026-03')
        self.assertEqual([(r['key'], r['cancelled'], r['state']) for r in rows], [('e2', True, 'pending')])

    def test_per_class_batch_entry_uses_enrollment(self):
        row = per_class_rows(YOGA, [enrollment('e1', '2026-03-02T22:00:00+00:00', student='ana')], [], '2026-03')[0]
        entry = batch_entry(row, YOGA, 5000, 'transferencia', date(2026, 3, 2))
        self.assertEqual(entry['enrollment_id'], 'e1')
        self.assertNotIn('month', entry)


class ScheduleTests(unittest.TestCase):
    def test_several_weekdays_for_several_weeks(self):
        # 2026-12-02 es miércoles: lunes y miércoles durante 2 semanas.
        rows = weekly_sessions('box', date(2026, 12, 2), time(19), 2, 10, 60, weekdays=[1, 3])
        self.assertEqual([r['starts_at'][:10] for r in rows], ['2026-12-02', '2026-12-07', '2026-12-09', '2026-12-14'])

    def test_without_weekdays_keeps_previous_behaviour(self):
        rows = weekly_sessions('box', date(2026, 12, 2), time(19), 3, 10, 60)
        self.assertEqual([r['starts_at'][:10] for r in rows], ['2026-12-02', '2026-12-09', '2026-12-16'])


if __name__ == '__main__':
    unittest.main()


class ClassDaysTests(unittest.TestCase):
    def test_only_days_with_classes_grouped_in_chile_time(self):
        from lib.activities import group_class_days
        rows = [dict(starts_at='2026-12-10T22:00:00+00:00'), dict(starts_at='2026-12-10T23:30:00+00:00'),
                dict(starts_at='2026-12-03T22:00:00Z'), dict(starts_at='2026-12-18T02:00:00+00:00')]
        self.assertEqual(group_class_days(rows), [(date(2026, 12, 3), ['19:00']), (date(2026, 12, 10), ['19:00', '20:30']),
                                                  (date(2026, 12, 17), ['23:00'])])


class OpenBoxDaysTests(unittest.TestCase):
    def test_days_follow_block_weekdays(self):
        from lib.registration_ui import openbox_days
        blocks = [dict(weekdays=[4], start_time='19:00:00', active=True), dict(weekdays=[4, 5], start_time='08:00:00', active=True),
                  dict(weekdays=[1], start_time='10:00:00', active=False)]
        days = openbox_days(blocks, date(2026, 12, 3), days=8)  # jueves 3 al jueves 10
        self.assertEqual(days, [(date(2026, 12, 3), ['08:00', '19:00']), (date(2026, 12, 4), ['08:00']),
                                (date(2026, 12, 10), ['08:00', '19:00'])])


class CalendarTests(unittest.TestCase):
    def test_only_enabled_days_are_accepted(self):
        from lib.class_calendar import resolve_day
        days = [(date(2026, 12, 3), ['19:00']), (date(2026, 12, 10), ['19:00'])]
        self.assertEqual(resolve_day('2026-12-10', days, date(2026, 12, 3)), date(2026, 12, 10))
        self.assertEqual(resolve_day('2026-12-04', days, date(2026, 12, 3)), date(2026, 12, 3))
        self.assertEqual(resolve_day(None, days, date(2026, 12, 3)), date(2026, 12, 3))
        self.assertEqual(resolve_day('basura', days, date(2026, 12, 3)), date(2026, 12, 3))


class PerClassGridTests(unittest.TestCase):
    def test_people_in_rows_and_one_column_per_class(self):
        from lib.service_billing import per_class_grid
        def e(eid, session, starts_at, **kw):
            return {**enrollment(eid, starts_at, **kw), 'session_id': session}
        rows = per_class_rows(YOGA, [e('a1', 's1', '2026-03-05T22:00:00+00:00', student='ana'),
                                     e('a2', 's2', '2026-03-12T22:00:00+00:00', student='ana'),
                                     e('p2', 's2', '2026-03-12T22:00:00+00:00', external='Pedro'),
                                     e('p3', 's3', '2026-03-12T23:30:00+00:00', external='Pedro')],
                              [dict(id='pay', activity_enrollment_id='a1', status='paid', amount=5000)], '2026-03')
        columns, grid, start = per_class_grid(YOGA, rows, date(2026, 3, 10))
        self.assertEqual([c['label'] for c in columns], ['Jue 05', 'Jue 12 19:00', 'Jue 12 20:30'])
        self.assertEqual(columns[0]['title'], 'Jueves 05/03 · 19:00')
        self.assertEqual(start, 1)
        ana, pedro = grid
        self.assertEqual(ana['name'], 'Ana Pérez')
        self.assertEqual([c['state'] for c in ana['cells']], ['paid', 'new', 'none'])
        self.assertEqual([c['state'] for c in pedro['cells']], ['none', 'new', 'new'])
        self.assertFalse(ana['cells'][2]['selectable'])
        entry = batch_entry(pedro['cells'][1], YOGA, 5000, 'efectivo', date(2026, 3, 12))
        self.assertEqual(entry['enrollment_id'], 'p2')
        import json
        json.dumps(dict(columns=columns, rows=grid))  # el componente necesita datos serializables


class SummaryTests(unittest.TestCase):
    def test_per_class_owes_past_unpaid_classes_and_pending(self):
        from datetime import datetime
        from lib.service_billing import service_summary
        from lib.utils import TZ
        now = datetime(2026, 3, 20, 12, tzinfo=TZ)
        participants = [dict(id='part', student_id='ana', external_name=None, students=dict(full_name='Ana Pérez'))]
        payments = [dict(id='p1', service_participant_id='part', activity_enrollment_id='e1', status='paid', amount=5000, paid_at='2026-03-06T12:00:00-03:00'),
                    dict(id='p2', service_participant_id='part', activity_enrollment_id=None, status='pending', amount=7000)]
        enrollments = [enrollment('e1', '2026-03-05T22:00:00+00:00', student='ana'),
                       enrollment('e2', '2026-03-12T22:00:00+00:00', external='Pedro'),
                       enrollment('e3', '2026-03-26T22:00:00+00:00', external='Pedro')]  # futura: aún no se debe
        summary = service_summary(YOGA, enrollments, participants, payments, now)
        self.assertEqual((summary['paid_month'], summary['owed'], summary['unpaid']), (5000, 12000, 1))
        self.assertEqual(len(summary['people']), 2)

    def test_monthly_owes_months_with_classes(self):
        from datetime import datetime
        from lib.service_billing import service_summary
        from lib.utils import TZ
        now = datetime(2026, 3, 20, 12, tzinfo=TZ)
        enrollments = [enrollment('e1', '2026-02-05T22:00:00+00:00', student='ana'),
                       enrollment('e2', '2026-03-05T22:00:00+00:00', student='ana')]
        summary = service_summary(BOX, enrollments, [], [], now)
        self.assertEqual((summary['owed'], summary['unpaid']), (40000, 2))
