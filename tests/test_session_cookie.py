import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / 'app.py')
PROFILE = dict(id='admin', full_name='Admin', role='admin', active=True)


def client(refresh_token='nuevo-token', profile=PROFILE):
    sb = MagicMock()
    sb.auth.refresh_session.return_value = SimpleNamespace(user=SimpleNamespace(id='admin'))
    sb.auth.get_session.return_value = SimpleNamespace(refresh_token=refresh_token)
    sb.table.return_value.select.return_value.eq.return_value.maybe_single.return_value.execute.return_value = \
        SimpleNamespace(data=profile)
    return sb


def scripts(app):
    return [h.proto.body for h in app.get('html') if 'document.cookie' in h.proto.body]


class SessionCookieTests(unittest.TestCase):
    def run_app(self, cookies, sb):
        app = AppTest.from_file(APP)
        nav = SimpleNamespace(title='Resumen', run=lambda: None)
        with patch('lib.auth._new_client', return_value=sb), patch('streamlit.navigation', return_value=nav), \
                patch('streamlit.context') as context:
            context.cookies = cookies
            app.run()
        return app

    def test_saved_cookie_restores_session_and_saves_new_token_for_7_days(self):
        sb = client()
        app = self.run_app({'ht_session': 'token-guardado'}, sb)
        self.assertFalse(app.exception)
        sb.auth.refresh_session.assert_called_once_with('token-guardado')
        self.assertEqual(app.session_state['profile'], PROFILE)
        self.assertEqual(len(app.text_input), 0)
        [script] = scripts(app)
        self.assertIn('ht_session=nuevo-token; Max-Age=604800', script)

    def test_invalid_cookie_shows_login_and_deletes_cookie(self):
        sb = client()
        sb.auth.refresh_session.side_effect = Exception('token revocado')
        app = self.run_app({'ht_session': 'token-viejo'}, sb)
        self.assertFalse(app.exception)
        self.assertNotIn('profile', app.session_state)
        self.assertTrue(app.text_input)
        [script] = scripts(app)
        self.assertIn('ht_session=; Max-Age=0', script)

    def test_inactive_account_is_not_restored(self):
        app = self.run_app({'ht_session': 'token'}, client(profile=dict(PROFILE, active=False)))
        self.assertNotIn('profile', app.session_state)
        self.assertTrue(app.text_input)

    def test_without_cookie_shows_login(self):
        sb = client()
        app = self.run_app({}, sb)
        sb.auth.refresh_session.assert_not_called()
        self.assertTrue(app.text_input)
        self.assertEqual(scripts(app), [])


if __name__ == '__main__':
    unittest.main()
