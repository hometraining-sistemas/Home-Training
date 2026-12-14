"""Reagendar: buscar al alumno y mover su reserva de OpenBox a otro horario."""
from datetime import date, timedelta
from html import escape

import streamlit as st
from lib.auth import db, is_admin
from lib.payments import all_rows, normalized
from lib.reagendar import reservas_reagendables
from lib.reservation_actions import dlg_reagendar
from lib.ui import page_header
from lib.utils import DIAS, MESES, hhmm, today_cl

if not is_admin():
    st.error("Esta sección está disponible para el administrador.")
    st.stop()

sb = db()
hoy = today_cl()

st.markdown("""
<style>
[class*="st-key-reserva_"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 14px 20px; }
[class*="st-key-reserva_"] [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
.ht-reserva .a { font-size: 16px; font-weight: 700; color: var(--text); }
.ht-reserva .b { font-size: 14px; color: var(--muted); margin-top: 4px; }
.ht-falta { display: inline-block; margin-left: 10px; padding: 3px 9px; border-radius: 99px; font-size: 11px; font-weight: 600; background: var(--amber-bg); color: var(--amber); }
</style>
""", unsafe_allow_html=True)


def dia_texto(dia):
    texto = f"{DIAS[dia.weekday()]} {dia.day} de {MESES[dia.month - 1]}".lower()
    if dia == hoy:
        return "Hoy, " + texto
    if dia == hoy + timedelta(days=1):
        return "Mañana, " + texto
    return texto.capitalize()


page_header("Reagendar", "Busca al alumno y mueve su reserva de OpenBox, o la clase a la que faltó, a otro día u horario")
if "_flash_insc" in st.session_state:
    st.success(st.session_state.pop("_flash_insc"))

alumnos = sorted(all_rows(lambda a, b: sb.table("students").select("id,full_name,nickname").eq("active", True).order("id").range(a, b)),
                 key=lambda x: normalized(x["full_name"]))
por_id = {x["id"]: x for x in alumnos}
elegido = st.selectbox("Alumno", list(por_id), index=None, key="reag_alumno", placeholder="Escribe el nombre o apodo",
                       format_func=lambda i: f"{por_id[i]['full_name']} · {por_id[i]['nickname']}")

reservas = reservas_reagendables(sb, hoy, elegido)
st.subheader("Reservas para reagendar" if elegido else "Reservas de hoy y mañana")
if not reservas:
    if elegido:
        st.info(f"{por_id[elegido]['full_name']} no tiene próximas reservas de OpenBox ni faltas en los últimos 30 días.")
    else:
        st.info("No hay reservas de OpenBox para hoy ni mañana. Busca a un alumno para ver sus próximas reservas y faltas.")
for reserva, clase, falto in reservas:
    bloque = clase["blocks"]
    etiqueta = '<span class="ht-falta">No asistió</span>' if falto else ""
    with st.container(key=f"reserva_{reserva['id']}"):
        datos, accion = st.columns([4, 1.3], vertical_alignment="center")
        datos.markdown(
            f'<div class="ht-reserva"><div class="a">{escape(reserva["students"]["full_name"])}{etiqueta}</div>'
            f'<div class="b">{dia_texto(date.fromisoformat(clase["session_date"]))} · {hhmm(bloque["start_time"])} a {hhmm(bloque["end_time"])}'
            f' · Bloque {escape(bloque["name"])}</div></div>', unsafe_allow_html=True)
        if accion.button("Reagendar", key=f"reag_{reserva['id']}", type="primary", icon=":material/event_repeat:", width="stretch"):
            dlg_reagendar(reserva, clase)
st.caption("Al reagendar, el alumno conserva la clase de su plan: no se descuenta otra. "
           "Las clases pasadas aparecen solo si se marcó «No asistió» en Asistencia.")
