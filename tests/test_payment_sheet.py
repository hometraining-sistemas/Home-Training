import unittest
from datetime import date
from lib.payment_sheet import build_rows

class SheetTests(unittest.TestCase):
 def setUp(self):
  self.students=[dict(id='a',full_name='Ana',nickname='Ani'),dict(id='b',full_name='Beto',nickname='Beto')]
  self.prefs=[dict(student_id='a',plan_id='p',amount=35000)]
  self.plans=[dict(id='p',name='OpenBox',active=True)]
  self.assignments=[dict(id='sp',student_id='a',plan_id='p',starts_on='2026-01-01',expires_on='2026-03-01',status='active')]
 def rows(self,payments=()): return build_rows(self.students,self.prefs,self.plans,self.assignments,list(payments),2026)
 def test_blank_does_not_mean_debt_and_missing_plan_cannot_be_charged(self):
  a,b=self.rows();self.assertEqual(a['cells'][3]['state'],'new');self.assertTrue(a['cells'][3]['selectable']);self.assertFalse(b['cells'][3]['selectable'])
 def test_full_month_covered_by_long_plan_is_not_renewed(self):
  cell=self.rows()[0]['cells'][1];self.assertEqual(cell['state'],'covered');self.assertFalse(cell['selectable'])
 def test_renewal_begins_after_previous_plan(self):
  cell=self.rows()[0]['cells'][2];self.assertEqual(cell['starts_on'],'2026-03-02')
 def test_bill_uses_plan_month_not_collection_month(self):
  p=dict(id='pay',student_id='a',student_plan_id='sp',status='paid',amount=35000,created_at='2026-04-01T12:00:00Z')
  a=self.rows([p])[0];self.assertEqual(a['cells'][0]['state'],'paid');self.assertEqual(a['cells'][3]['state'],'new')
 def test_explicit_billing_month_and_mixed_status(self):
  p=dict(id='pay',student_id='a',student_plan_id='sp',status='paid',amount=35000,billing_month='2026-04-01')
  q={**p,'id':'pending','status':'pending','amount':5000}
  c=self.rows([p,q])[0]['cells'][3];self.assertTrue(c['mixed']);self.assertEqual(c['amount'],5000);self.assertEqual(c['payment_ids'],['pending'])
 def test_void_and_services_do_not_mark_plan_as_paid(self):
  p=dict(id='pay',student_id='a',student_plan_id='sp',status='void',amount=35000,billing_month='2026-04-01')
  q={**p,'status':'paid','service_participant_id':'extra'}
  self.assertEqual(self.rows([p,q])[0]['cells'][3]['state'],'new')
 def test_multiple_pending_need_individual_review(self):
  p=dict(id='p1',student_id='a',student_plan_id='sp',status='pending',amount=10000,billing_month='2026-04-01')
  c=self.rows([p,{**p,'id':'p2'}])[0]['cells'][3];self.assertFalse(c['selectable']);self.assertEqual(c['amount'],20000)


def checkout_app():
 import streamlit as st
 from lib.payment_sheet import checkout
 from lib.utils import today_cl
 cells=[dict(key='ana:2025-01',student_id='ana',name='Ana',month='2025-01',payment_ids=['pending'],amount=35000,expected_amount=35000,agreed_amount=35000,plan='OpenBox',plan_id='p',starts_on='2025-01-01',validity_days=30)]
 if st.session_state.get('checkout_multiple'):
  cells.append({**cells[0],'key':'beto:2025-01','student_id':'beto','name':'Beto','payment_ids':['pending-beto']})
 checkout(cells,'test-request',today_cl())


class CheckoutTests(unittest.TestCase):
 def app(self):
  from streamlit.testing.v1 import AppTest
  from tests.test_payments import PaymentDB
  from types import SimpleNamespace
  database=PaymentDB()
  def rpc(name,payload):
   database.calls.append((name,payload))
   return SimpleNamespace(execute=lambda:SimpleNamespace(data=['pending']))
  database.rpc=rpc
  app=AppTest.from_function(checkout_app)
  app.session_state['sb']=database
  app.session_state['profile']=dict(id='admin',role='admin')
  app.run()
  return app,database
 def test_single_payment_has_only_one_method_selector(self):
  app,_=self.app()
  self.assertEqual(len(app.selectbox),1)
  self.assertEqual(app.selectbox[0].label,'Forma de pago')
 def test_multiple_payments_show_selected_method_without_generic_option(self):
  app,_=self.app()
  app.session_state['checkout_multiple']=True
  app.run()
  app.selectbox(key='sheet_common_test-request_method').select('transferencia').run()
  for key in ['method_test-request_ana:2025-01','method_test-request_beto:2025-01']:
   options=app.selectbox(key=key).options
   self.assertEqual(app.selectbox(key=key).value,'transferencia')
   self.assertEqual(options.count('Transferencia'),1)
   self.assertNotIn('Usar forma general',options)
  app.selectbox(key='method_test-request_beto:2025-01').select('efectivo').run()
  self.assertEqual(app.selectbox(key='method_test-request_ana:2025-01').value,'transferencia')
  self.assertEqual(app.selectbox(key='method_test-request_beto:2025-01').value,'efectivo')
  app.selectbox(key='sheet_common_test-request_method').select('debito').run()
  for key in ['method_test-request_ana:2025-01','method_test-request_beto:2025-01']:
   self.assertEqual(app.selectbox(key=key).value,'debito')
 def test_requires_method_before_writing(self):
  app,database=self.app()
  next(b for b in app.button if b.label=='Confirmar 1 pago(s)').click().run()
  self.assertFalse(database.calls)
  self.assertTrue(any('Selecciona' in e.value for e in app.error))
 def test_amount_updates_total_and_one_batch_is_submitted(self):
  app,database=self.app()
  app.number_input(key='amount_ana:2025-01').set_value(32000).run()
  self.assertTrue(any('$32.000' in m.value for m in app.markdown))
  app.selectbox(key='sheet_common_test-request_method').select('transferencia').run()
  next(b for b in app.button if b.label=='Confirmar 1 pago(s)').click().run()
  self.assertFalse(app.exception)
  self.assertEqual(len(database.calls),1)
  name,payload=database.calls[0]
  self.assertEqual(name,'register_payment_batch')
  entry=payload['p_entries'][0]
  self.assertEqual(entry['amount'],32000)
  self.assertEqual(entry['expected_amount'],35000)
  self.assertEqual(entry['method'],'transferencia')
  self.assertEqual(entry['payment_ids'],['pending'])
