from html import escape

import streamlit as st
from lib.auth import current_profile, keep_session, login_screen, logout, is_admin
from lib.ui import inject_css, loading_skeleton, brand_splash

st.set_page_config(page_title="Home Training · Gestión", page_icon=":material/fitness_center:", layout="wide")

# El mismo espacio visual se conserva desde el callback hasta terminar el panel.
entering = st.session_state.get("_login_transition", False)
with st.container(key="transition"):
    if entering:
        transition = st.markdown(brand_splash("Preparando tu panel…"), unsafe_allow_html=True)
    else:
        transition = st.empty()

inject_css()
keep_session()

if not current_profile():
    with st.container(key="login_content"):
        login_screen(transition)
    st.stop()

# Páginas registradas. El menú lateral muestra solo las principales; el resto va en «Más opciones».
P = {
    "resumen": st.Page("views/resumen.py", title="Resumen", icon=":material/home:", default=True),
    "alumnos": st.Page("views/alumnos.py", title="Alumnos", icon=":material/group:"),
    "asistencia": st.Page("views/asistencia.py", title="Asistencia", icon=":material/fact_check:"),
    "reagendar": st.Page("views/reagendar.py", title="Reagendar", icon=":material/event_repeat:"),
    "pagos": st.Page("views/planes_pagos.py", title="Pagos", icon=":material/payments:"),
    "bloques": st.Page("views/bloques.py", title="Horarios", icon=":material/calendar_month:"),
    "wsp": st.Page("views/inscripciones.py", title="Inscripciones WhatsApp", icon=":material/chat:"),
    "personalizadas": st.Page("views/personalizadas.py", title="Clases personalizadas", icon=":material/fitness_center:"),
    "servicios": st.Page("views/servicios.py", title="Servicios extra", icon=":material/spa:"),
    "planes": st.Page("views/planes.py", title="Planes", icon=":material/sell:"),
    "profesores": st.Page("views/profesores.py", title="Profesores", icon=":material/school:"),
    "indicadores": st.Page("views/indicadores.py", title="Indicadores", icon=":material/bar_chart:"),
    "registro": st.Page("views/registro.py", title="Registro de cambios", icon=":material/history:"),
    "exportar": st.Page("views/exportar.py", title="Exportar a Excel", icon=":material/upload:"),
    "importar": st.Page("views/importar.py", title="Importar desde Excel", icon=":material/upload_file:"),
}
if is_admin():
    principales = ["resumen", "alumnos", "asistencia", "reagendar", "pagos", "bloques", "personalizadas", "servicios"]
    mas = ["planes", "profesores", "indicadores", "registro", "exportar", "importar"]
    # Registrada para abrirla desde Resumen, sin duplicarla en el menú.
    pages = [P[k] for k in principales + mas] + [P["wsp"]]
else:
    P["asistencia"] = st.Page("views/asistencia.py", title="Clases y asistencia", icon=":material/calendar_today:", default=True)
    principales = ["asistencia"]
    mas = []
    pages = [P[k] for k in principales]
# Valores por defecto en español para todos los campos (fecha día/mes/año y texto de los selectores).
# Se aplica tanto a st.xxx como a columnas y contenedores (c1.date_input, etc.).
from streamlit.delta_generator import DeltaGenerator as _DG

if not getattr(_DG.date_input, "_ht", False):
    def _con_defectos(orig, defectos):
        def f(*a, **k):
            for clave, valor in defectos.items():
                k.setdefault(clave, valor)
            return orig(*a, **k)
        f._ht = True
        return f

    for _nombre, _def in (("date_input", {"format": "DD/MM/YYYY"}), ("selectbox", {"placeholder": "Elige una opción"}),
                          ("multiselect", {"placeholder": "Elige una o más opciones"})):
        setattr(_DG, _nombre, _con_defectos(getattr(_DG, _nombre), _def))
        setattr(st, _nombre, _con_defectos(getattr(st, _nombre), _def))
st.logo("assets/logo.webp", size="large")
pages.append(st.Page("views/clase_asistencia.py", title="Detalle de clase", url_path="clase-asistencia", icon=":material/fact_check:"))
nav = st.navigation(pages, position="hidden")
with st.sidebar:
    _activa = next((k for k, pg in P.items() if pg.title == nav.title), "")
    if _activa == "wsp":
        _activa = "resumen"
    if nav.title == "Detalle de clase":
        _activa = "asistencia"
    st.markdown(f"<style>.st-key-nav_{_activa} a {{ background: var(--lime-bg) !important; }}"
                f".st-key-nav_{_activa} a p, .st-key-nav_{_activa} a span {{ color: var(--lime-text) !important; font-weight: 600; }}</style>",
                unsafe_allow_html=True)
    for k in principales:
        with st.container(key=f"nav_{k}"):
            st.page_link(P[k])
    if mas:
        with st.expander("Más opciones", expanded=nav.title in {P[k].title for k in mas}):
            for k in mas:
                with st.container(key=f"nav_{k}"):
                    st.page_link(P[k])
    _p = current_profile()
    st.markdown(
        f'<div style="padding-bottom:14px"><div class="ht-card" style="padding:12px;margin:20px 8px 0;border-radius:10px">'
        f'<div style="font-size:13px;font-weight:600;color:#fff">{escape(_p["full_name"])}</div>'
        f'<div style="font-size:11px;color:#9ba3a6">{"Administrador" if _p["role"] == "admin" else "Profesor"}</div></div></div>',
        unsafe_allow_html=True)
    st.markdown('<div style="height:10px"></div>', unsafe_allow_html=True)
    if st.button("Cerrar sesión", width="stretch"):
        logout()

loading = transition
# La capa de carga solo aparece al cambiar de página. Al interactuar dentro de la misma página
# (cambiar de actividad, fecha, filtros) el contenido se mantiene visible mientras se actualiza.
changing_page = st.session_state.get("_rendered_page") != nav.title
if not entering and changing_page:
    loading.markdown(loading_skeleton("Cargando " + nav.title.lower() + "…"), unsafe_allow_html=True)
try:
    with st.container(key="page_content"):
        nav.run()
finally:
    st.session_state["_rendered_page"] = nav.title
    st.session_state.pop("_login_transition", None)
    loading.empty()
