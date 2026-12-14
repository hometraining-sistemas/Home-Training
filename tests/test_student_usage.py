import unittest
from datetime import date

from lib.student_usage import review_usage,relevant_plan,remaining


def plan(**extra):
 return dict(dict(id='plan',student_id='student',status='active',starts_on='2026-11-01',expires_on='2026-11-30',open_box_total=8,open_box_used=1,personal_total=0,personal_used=0),**extra)


def reservation(**extra):
 return dict(dict(id='enrollment',student_id='student',block_session_id='class',student_plan_id='plan',status='enrolled',block_sessions=dict(session_date='2026-11-13',blocks=dict(name='A'))),**extra)


class UsageTests(unittest.TestCase):
 def test_current_plan_wins_over_renewal_that_has_not_started(self):
  current=plan();future=plan(id='future',starts_on='2026-12-01',expires_on='2026-12-31')
  self.assertEqual(relevant_plan([future,current],date(2026,11,13))['id'],'plan')
 def test_reservation_and_attendance_do_not_double_count_uncovered_class(self):
  e=reservation(student_plan_id=None);a=dict(e,status='present')
  result=review_usage([e],[a],[],date(2026,11,13))['student']
  self.assertEqual(result['present_uncovered'],1)
  self.assertEqual(result['reservations_uncovered'],1)
  self.assertEqual(len(result['details']),1)
 def test_consumed_last_class_is_covered_even_when_plan_is_exhausted(self):
  p=plan(status='exhausted',open_box_used=8)
  result=review_usage([reservation()],[dict(reservation(),status='present')],[p],date(2026,11,13))['student']
  self.assertEqual(result['present_uncovered'],0)
  self.assertEqual(result['reservations_uncovered'],0)
  self.assertEqual(remaining(p),0)
 def test_outside_validity_and_overuse_are_visible(self):
  p=plan(expires_on='2026-11-10',open_box_used=10)
  result=review_usage([reservation()],[dict(reservation(),status='present')],[p],date(2026,11,13))['student']
  self.assertEqual(result['details'][0]['Revisión'],'Fuera de vigencia')
  self.assertEqual(result['excess'],2)
 def test_cancelled_reservation_without_attendance_does_not_create_alert(self):
  result=review_usage([reservation(status='cancelled',student_plan_id=None)],[],[],date(2026,11,13))
  self.assertNotIn('student',result)
 def test_legacy_attendance_uses_its_original_plan(self):
  result=review_usage([], [dict(reservation(),status='present')],[plan()],date(2026,11,13))['student']
  self.assertEqual(result['present_uncovered'],0)
 def test_unlimited_plan_has_no_artificial_overage(self):
  p=plan(open_box_total=None,open_box_used=80)
  self.assertIsNone(remaining(p))
  self.assertEqual(review_usage([],[],[p],date(2026,11,13))['student']['excess'],0)


class ClassesLeftTests(unittest.TestCase):
    def test_labels(self):
        from lib.student_usage import classes_left
        plan = dict(status='active', starts_on='2026-12-01', expires_on='2026-12-30', open_box_total=12, open_box_used=11)
        self.assertEqual(classes_left([plan], '2026-12-10'), ('Le queda 1 clase', 'ok'))
        self.assertEqual(classes_left([dict(plan, open_box_used=12)], '2026-12-10'), ('Sin clases disponibles', 'warn'))
        self.assertEqual(classes_left([dict(plan, open_box_total=None)], '2026-12-10'), ('Clases ilimitadas', 'ok'))
        self.assertEqual(classes_left([plan], '2027-01-05'), ('Sin plan vigente', 'warn'))
        self.assertEqual(classes_left([dict(plan, status='cancelled')], '2026-12-10'), ('Sin plan vigente', 'warn'))
        self.assertEqual(classes_left([], '2026-12-10'), ('Sin plan vigente', 'warn'))


class PlanStatusTests(unittest.TestCase):
    def test_bar_values_and_expired(self):
        from lib.student_usage import plan_status
        plan = dict(status='active', starts_on='2026-12-01', expires_on='2026-12-30', open_box_total=12, open_box_used=0)
        self.assertEqual({k: plan_status([plan], '2026-12-10')[k] for k in ('kind', 'left', 'total', 'used')},
                         dict(kind='ok', left=12, total=12, used=0))
        self.assertEqual(plan_status([plan], '2027-01-05')['kind'], 'expired')
        self.assertEqual(plan_status([], '2026-12-10')['kind'], 'none')
        self.assertEqual(plan_status([dict(plan, open_box_used=12)], '2026-12-10')['kind'], 'empty')
