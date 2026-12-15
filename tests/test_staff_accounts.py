import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from lib.staff_accounts import create_teacher, change_password, change_email, account_emails, _authorized_client, AccountError

class AccountTests(unittest.TestCase):
 def test_teacher_never_gets_privileged_client(self):
  with patch('lib.staff_accounts.is_admin',return_value=False),patch('lib.staff_accounts.create_client') as create:
   with self.assertRaises(AccountError):_authorized_client()
   create.assert_not_called()
 def test_revoked_admin_is_rechecked(self):
  client=MagicMock();client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=dict(role='teacher',active=True)
  session=MagicMock();session.auth.get_user.return_value.user=SimpleNamespace(id='admin')
  with patch('lib.staff_accounts.is_admin',return_value=True),patch('lib.staff_accounts.configured',return_value=True),patch('lib.staff_accounts.current_profile',return_value=dict(id='admin')),patch('lib.staff_accounts.db',return_value=session),patch('lib.staff_accounts.create_client',return_value=client),patch('lib.staff_accounts.st.secrets',{'SUPABASE_URL':'https://test.invalid','SUPABASE_SERVICE_ROLE_KEY':'fake-server-key'}):
   with self.assertRaises(AccountError):_authorized_client()
   client.auth.admin.create_user.assert_not_called()
 def client(self):
  client=MagicMock();client.auth.admin.create_user.return_value.user=SimpleNamespace(id='teacher')
  return client
 def test_create_teacher_sets_role_and_active_without_password_in_profile(self):
  client=self.client()
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   self.assertEqual(create_teacher(' Profe ','PROFE@TEST.INVALID','test-password-123'),'teacher')
  attrs=client.auth.admin.create_user.call_args.args[0]
  self.assertEqual(attrs['email'],'profe@test.invalid');self.assertTrue(attrs['email_confirm'])
  client.table.return_value.update.assert_called_once_with(dict(full_name='Profe',role='teacher',active=True))
 def test_profile_failure_rolls_back_only_new_account(self):
  client=self.client();client.table.return_value.update.return_value.eq.return_value.execute.side_effect=RuntimeError('db error')
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   with self.assertRaises(AccountError):create_teacher('Profe','p@test.invalid','test-password-123')
  client.auth.admin.delete_user.assert_called_once_with('teacher')
 def test_weak_password_rejected_before_auth(self):
  with patch('lib.staff_accounts._authorized_client') as auth:
   with self.assertRaises(AccountError):change_password('teacher','123')
   auth.assert_not_called()
 def test_password_update_targets_selected_teacher(self):
  client=self.client();client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=dict(id='teacher',role='teacher')
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):change_password('teacher','new-test-password')
  client.auth.admin.update_user_by_id.assert_called_once_with('teacher',dict(password='new-test-password'))
 def test_administrator_password_can_be_changed(self):
  client=self.client();client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=dict(id='admin',role='admin')
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   client.auth.admin.update_user_by_id.return_value.user=SimpleNamespace(id='admin',email='admin@test.invalid')
   self.assertEqual(change_password('admin','new-test-password'),'admin@test.invalid')
  client.auth.admin.update_user_by_id.assert_called_once_with('admin',dict(password='new-test-password'))
 def test_password_of_unknown_account_is_rejected(self):
  client=self.client();client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=None
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   with self.assertRaises(AccountError):change_password('missing','new-test-password')
  client.auth.admin.update_user_by_id.assert_not_called()

 def test_details_return_only_display_fields(self):
  from lib.staff_accounts import account_details
  client=self.client()
  client.auth.admin.get_user_by_id.return_value.user=SimpleNamespace(email='profe@test.invalid',phone=None,created_at='2026-01-01T10:00:00Z',last_sign_in_at=None,email_confirmed_at='2026-01-01T10:00:00Z',user_metadata={'private':'not-for-display'})
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   details=account_details('teacher')
  self.assertEqual(details['email'],'profe@test.invalid')
  self.assertEqual(set(details),{'email','phone','created_at','last_sign_in_at','email_confirmed_at'})
  client.auth.admin.get_user_by_id.assert_called_once_with('teacher')

 def test_email_update_preserves_account_id_and_confirms_email(self):
  client=self.client()
  client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=dict(id='teacher',role='teacher')
  client.auth.admin.update_user_by_id.return_value.user=SimpleNamespace(id='teacher',email='new@test.invalid')
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):change_email('teacher',' NEW@TEST.INVALID ')
  client.auth.admin.update_user_by_id.assert_called_once_with('teacher',dict(email='new@test.invalid',email_confirm=True))
  client.auth.admin.create_user.assert_not_called()
 def test_invalid_email_rejected_before_admin_client(self):
  with patch('lib.staff_accounts._authorized_client') as auth:
   with self.assertRaises(AccountError):change_email('teacher','invalid')
   auth.assert_not_called()
 def test_admin_email_cannot_be_changed_from_teacher_editor(self):
  client=self.client();client.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value.data=dict(id='admin',role='admin')
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   with self.assertRaises(AccountError):change_email('admin','new@test.invalid')
  client.auth.admin.update_user_by_id.assert_not_called()
 def test_account_emails_accepts_paginated_lists_and_response_objects(self):
  for wrapped in (False,True):
   with self.subTest(wrapped=wrapped):
    client=self.client();first=[SimpleNamespace(id=str(i),email=f'p{i}@test.invalid') for i in range(100)];last=[SimpleNamespace(id='last',email='last@test.invalid')]
    client.auth.admin.list_users.side_effect=[SimpleNamespace(users=first),SimpleNamespace(users=last)] if wrapped else [first,last]
    with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):emails=account_emails()
    self.assertEqual(len(emails),101);self.assertEqual(emails['last'],'last@test.invalid')
    self.assertEqual(client.auth.admin.list_users.call_args.kwargs['page'],2)
 def test_account_access_error_explains_server_key_without_leaking_details(self):
  client=self.client();exc=RuntimeError('sensitive-secret');exc.status=403;exc.code='not_admin'
  client.auth.admin.list_users.side_effect=exc
  with patch('lib.staff_accounts._authorized_client',return_value=(client,'admin')):
   with self.assertRaises(AccountError) as result:account_emails()
  self.assertIn('SUPABASE_SERVICE_ROLE_KEY',str(result.exception))
  self.assertNotIn('sensitive-secret',str(result.exception))
