import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import streamlit as st
from streamlit.testing.v1 import AppTest


class LoginTests(unittest.TestCase):
    def test_empty_fields_do_not_call_auth(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
        with patch('lib.auth.login') as login:
            app.button[0].click().run()
            login.assert_not_called()
        self.assertFalse(app.exception)
        self.assertEqual(app.error[0].value, 'Ingresa tu correo y contraseña.')

    def test_failed_login_is_submitted_once(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
        app.text_input(key='login_email').input('test@example.com')
        app.text_input(key='login_password').input('dummy')
        with patch('lib.auth.login', return_value='Correo o contraseña incorrectos.') as login:
            app.button[0].click().run()
            login.assert_called_once_with('test@example.com', 'dummy')
        self.assertFalse(app.exception)
        self.assertEqual(app.error[0].value, 'Correo o contraseña incorrectos.')
        self.assertFalse(any('ht-loading" role=' in x.value for x in app.markdown))

    def test_success_opens_panel_and_clears_password(self):
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
        app.text_input(key='login_email').input('test@example.com')
        app.text_input(key='login_password').input('dummy')

        def authenticate(email, password):
            st.session_state['profile'] = {'id': 'test', 'full_name': 'Test', 'role': 'admin'}
            return None

        def render_panel():
            # La capa completa sigue activa durante la carga de la página.
            self.assertTrue(st.session_state.get('_login_transition'))
            st.write('Panel cargado')

        nav = SimpleNamespace(title='Resumen', run=render_panel)
        with patch('lib.auth.login', side_effect=authenticate) as login, patch('streamlit.navigation', return_value=nav):
            app.button[0].click().run()
            login.assert_called_once()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.text_input), 0)
        self.assertNotIn('login_password', app.session_state)
        self.assertNotIn('_login_transition', app.session_state)
        self.assertTrue(any(x.value == 'Panel cargado' for x in app.markdown))
        self.assertFalse(any('ht-loading" role=' in x.value for x in app.markdown))

    def test_teacher_success_loads_actual_attendance_page(self):
        from tests.test_staff_attendance import fixture
        app = AppTest.from_file(str(Path(__file__).resolve().parents[1] / 'app.py')).run()
        app.text_input(key='login_email').input('teacher@test.invalid')
        app.text_input(key='login_password').input('fake-password')
        def authenticate(email, password):
            st.session_state['sb'] = fixture()
            st.session_state['profile'] = dict(id='teacher', full_name='Profesor ficticio', role='teacher', active=True)
            return None
        with patch('lib.auth.login', side_effect=authenticate):
            app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(sum(b.label=='Abrir lista' for b in app.button),4)
        self.assertNotIn('_login_transition',app.session_state)
        self.assertFalse(any('ht-loading" role=' in m.value for m in app.markdown))
