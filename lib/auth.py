"""Login con Supabase Auth. Cada sesión usa su propio cliente con el token del usuario,
así las reglas de seguridad (RLS) de la base de datos se aplican siempre.

La sesión se recuerda 7 días en una cookie del navegador con el token de renovación de Supabase:
al volver a abrir la app (o recargar la página) se entra sin escribir la clave otra vez."""
import json

import streamlit as st
import httpx
from supabase import create_client, ClientOptions
from lib.http_cache import SessionReadTransport


SESSION_COOKIE = "ht_session"
SESSION_DAYS = 7


def _new_client():
    http = httpx.Client(transport=SessionReadTransport(), timeout=30)
    # Sin renovación automática en segundo plano: el token se renueva al inicio de cada ejecución
    # (keep_session), así la cookie siempre guarda el token de renovación vigente.
    return create_client(st.secrets["SUPABASE_URL"], st.secrets["SUPABASE_KEY"],
                         options=ClientOptions(httpx_client=http, auto_refresh_token=False))


def db():
    """Cliente de base de datos de la sesión actual (con el usuario logueado)."""
    return st.session_state["sb"]


def current_profile():
    return st.session_state.get("profile")


def is_admin():
    p = current_profile()
    return bool(p and p["role"] == "admin")


def login(email: str, password: str):
    sb = _new_client()
    try:
        res = sb.auth.sign_in_with_password({"email": email, "password": password})
    except Exception:
        return "Correo o contraseña incorrectos."
    prof = sb.table("profiles").select("*").eq("id", res.user.id).maybe_single().execute()
    profile = prof.data if prof else None
    if not profile or not profile["active"]:
        sb.auth.sign_out()
        return "Tu cuenta aún no está activa. Pídele al administrador que la active."
    st.session_state["sb"] = sb
    st.session_state["profile"] = profile
    return None


def _set_cookie(value, max_age):
    """Escribe (o borra con max_age=0) la cookie de sesión en el navegador."""
    cookie = json.dumps(f"{SESSION_COOKIE}={value}; Max-Age={max_age}; Path=/; SameSite=Lax")
    st.html(f"<script>document.cookie = {cookie} + (location.protocol === 'https:' ? '; Secure' : '');</script>",
            unsafe_allow_javascript=True)


def _restore_from_cookie():
    """Recupera la sesión guardada en la cookie. Devuelve True si quedó iniciada."""
    token = st.context.cookies.get(SESSION_COOKIE)
    if not token:
        return False
    try:
        sb = _new_client()
        res = sb.auth.refresh_session(token)
        prof = sb.table("profiles").select("*").eq("id", res.user.id).maybe_single().execute()
        profile = prof.data if prof else None
    except Exception:
        profile = None
    if not profile or not profile["active"]:
        st.session_state["_session_cookie"] = None
        _set_cookie("", 0)
        return False
    st.session_state["sb"] = sb
    st.session_state["profile"] = profile
    return True


def keep_session():
    """Al inicio de cada ejecución: recupera la sesión de la cookie, renueva el token si está por
    vencer y deja la cookie al día (cada renovación entrega un token de renovación nuevo)."""
    if st.session_state.pop("_forget_session", False):
        _set_cookie("", 0)
    if not current_profile():
        # La cookie se lee una sola vez por pestaña: tras cerrar sesión o un intento fallido no se reusa.
        if "_session_cookie" in st.session_state or not _restore_from_cookie():
            return
    try:
        session = db().auth.get_session()
        token = session.refresh_token if session else None
    except Exception:
        return
    if token and token != st.session_state.get("_session_cookie"):
        st.session_state["_session_cookie"] = token
        _set_cookie(token, SESSION_DAYS * 24 * 3600)


def logout():
    sb = st.session_state.get("sb")
    if sb:
        try:
            # Solo esta sesión: no cierra la cuenta en los otros dispositivos.
            sb.auth.sign_out({"scope": "local"})
        except Exception:
            pass
    st.session_state.clear()
    # La cookie se borra en la ejecución siguiente (keep_session): st.rerun corta esta.
    st.session_state["_session_cookie"] = None
    st.session_state["_forget_session"] = True
    st.rerun()


LOGIN_CSS = """
<style>
  [data-testid="stSidebar"], [data-testid="stHeader"] { display: none; }
  .block-container { padding: 0 !important; max-width: 100% !important; }
  [data-testid="stHorizontalBlock"] { gap: 0 !important; }
  [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { gap: 0 !important; }
  [data-testid="stColumn"] > [data-testid="stVerticalBlock"] { min-height: calc(100vh - 128px); justify-content: center; }
  [data-testid="stColumn"]:nth-of-type(1) { background: #131606; padding: 64px; }
  [data-testid="stColumn"]:nth-of-type(2) { padding: 64px 32px; }
  [data-testid="stColumn"]:nth-of-type(2) > [data-testid="stVerticalBlock"] { align-items: center; }
  [data-testid="stColumn"]:nth-of-type(2) [data-testid="stForm"] { width: min(420px, 100%); padding: 32px; border-radius: 16px; }
  .ht-login-logo { display: block; max-width: 100%; height: auto; aspect-ratio: 387 / 220; margin-bottom: 16px; }
  .ht-login-h { font-size: 36px; font-weight: 700; color: #fff; line-height: 1.2; margin: 8px 0 0; }
  .ht-login-p { font-size: 16px; color: #9ba3a6; margin: 16px 0 8px; }
  .ht-bullet { display: flex; align-items: center; gap: 10px; color: #fff; font-size: 15px; margin-top: 14px; }
  .ht-bullet i { width: 8px; height: 8px; border-radius: 50%; background: #d0ff00; flex: none; }
  .ht-login-t { font-size: 24px; font-weight: 700; color: var(--text); margin: 0 0 6px; }
  .ht-login-s { font-size: 13px; color: var(--muted); margin: 0 0 8px; }
  @media (max-width: 900px) {
    [data-testid="stColumn"] > [data-testid="stVerticalBlock"] { min-height: auto; }
    [data-testid="stColumn"]:nth-of-type(1) { padding: 32px 24px; }
    [data-testid="stColumn"]:nth-of-type(2) { padding: 24px 16px 48px; }
    .ht-login-h { font-size: 26px; }
    .st-key-login_content > [data-testid="stHorizontalBlock"] { flex-direction: column; }
    .st-key-login_content > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { width: 100% !important; flex: 1 1 auto !important; }
  }
  @media (max-width: 600px) {
    .ht-login-p, .ht-bullet { display: none; }
    .ht-login-h { font-size: 22px; }
    .ht-login-logo { width: 150px; height: auto; }
    .st-key-login_content [data-testid="stForm"] { padding: 24px !important; }
  }
</style>
"""


def _submit_login(placeholder):
    """Autentica antes del render: evita dibujar el login y luego repetir el script."""
    from lib.ui import brand_splash

    email = st.session_state.get("login_email", "").strip()
    password = st.session_state.get("login_password", "")
    if not email or not password:
        st.session_state["login_error"] = "Ingresa tu correo y contraseña."
        return
    placeholder.markdown(brand_splash("Verificando tu cuenta…"), unsafe_allow_html=True)
    try:
        error = login(email, password)
        if error:
            st.session_state["login_error"] = error
        else:
            st.session_state["_login_transition"] = True
            st.session_state.pop("login_error", None)
            st.session_state.pop("login_password", None)
    except Exception:
        st.session_state["login_error"] = "No pudimos conectar. Intenta nuevamente."
    finally:
        # En éxito el panel retira esta misma capa cuando sus datos estén listos.
        if not st.session_state.get("_login_transition"):
            placeholder.empty()


def login_screen(transition):
    from lib.ui import logo_img

    st.html(LOGIN_CSS)
    marca, form = st.columns(2)
    with marca:
        st.html(
            logo_img(220, "ht-login-logo") +
            '<div class="ht-login-h">Alumnos, planes y asistencia en un solo lugar.</div>'
            '<div class="ht-login-p">Reemplaza las planillas de Excel por un sistema con acceso para el '
            'administrador y para cada profesor.</div>'
            '<div class="ht-bullet"><i></i>El administrador gestiona alumnos, bloques, horarios e inscripciones</div>'
            '<div class="ht-bullet"><i></i>Cualquier profesor puede pasar asistencia en los bloques open box</div>'
            '<div class="ht-bullet"><i></i>Queda registro de quién pasó cada lista</div>')
    with form:
        with st.form("login", enter_to_submit=True):
            st.html('<div class="ht-login-t">Iniciar sesión</div>'
                    '<div class="ht-login-s">Según tu cuenta verás el panel de administrador o la vista de profesor.</div>')
            email = st.text_input("CORREO ELECTRÓNICO", placeholder="nombre@hometraining.cl", key="login_email")
            password = st.text_input("CONTRASEÑA", type="password", key="login_password")
            st.form_submit_button("Ingresar", type="primary", width="stretch", on_click=_submit_login, args=(transition,))
        if error := st.session_state.pop("login_error", None):
            st.error(error)
