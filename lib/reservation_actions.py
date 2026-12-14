"""Acciones de reservas guardadas, compartidas por Inscritos y la revisión."""
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import streamlit as st
from lib.auth import db
from lib.class_calendar import class_day_picker, openbox_days
from lib.utils import today_cl, hhmm
from lib.schedule import reschedule_options, destination_label

TZ = ZoneInfo('America/Santiago')

def plazo(ses: dict) -> datetime:
    """Último momento para cancelar sin perder la clase (regla de cada bloque)."""
    b = ses["blocks"]
    d = datetime.fromisoformat(ses["session_date"]).date() - timedelta(days=b["cancel_days_before"])
    return datetime.combine(d, time.fromisoformat(str(b["cancel_until"])[:8]), TZ)


def ajustar_devolucion(enr_id: str, devolver: bool):
    """Deja la clase devuelta o no según decida el administrador (el sistema devuelve solo si es a tiempo)."""
    sb = db()
    e = sb.table("enrollments").select("student_plan_id,refunded").eq("id", enr_id).execute().data[0]
    if not e["student_plan_id"] or bool(e["refunded"]) == devolver:
        return
    pl = sb.table("student_plans").select("open_box_used,status").eq("id", e["student_plan_id"]).execute().data[0]
    if devolver:
        sb.table("student_plans").update({"open_box_used": max(pl["open_box_used"] - 1, 0),
                                          "status": "active" if pl["status"] == "exhausted" else pl["status"]}).eq("id", e["student_plan_id"]).execute()
    else:
        sb.table("student_plans").update({"open_box_used": pl["open_box_used"] + 1}).eq("id", e["student_plan_id"]).execute()
    sb.table("enrollments").update({"refunded": devolver}).eq("id", enr_id).execute()


def cancelar_inscripcion(enr_id: str, devolver: bool):
    sb = db()
    sb.table("enrollments").update({"status": "cancelled"}).eq("id", enr_id).execute()
    ajustar_devolucion(enr_id, devolver)


@st.dialog("Cancelar inscripción", width="medium")
def dlg_cancelar(enr: dict, ses: dict):
    sb = db()
    a_tiempo = datetime.now(TZ) <= plazo(ses)
    al = enr["students"]
    st.markdown(f"**{al['full_name']}** · Bloque {ses['blocks']['name']} · {ses['session_date']}")
    st.caption(f"Plazo para cancelar: {plazo(ses):%d-%m-%Y %H:%M}. " + ("Está dentro de plazo." if a_tiempo else "Está fuera de plazo."))
    dev = st.radio("¿Qué pasa con la clase del plan?", ["Devolver la clase al alumno", "No devolver (se pierde la clase)"],
                   index=0 if a_tiempo else 1, key=f"dev_{enr['id']}")
    c1, c2 = st.columns(2)
    if c1.button("Volver", width="stretch"):
        st.rerun()
    if c2.button("Cancelar inscripción", type="primary", width="stretch"):
        cancelar_inscripcion(enr["id"], dev.startswith("Devolver"))
        st.session_state["_flash_insc"] = f"Inscripción de {al['nickname']} cancelada."
        st.rerun()


@st.dialog("Reagendar inscripción", width="medium")
def dlg_reagendar(enr: dict, ses: dict):
    sb = db()
    al = enr["students"]
    st.markdown(f"**{al['full_name']}** · hoy en Bloque {ses['blocks']['name']} · {ses['session_date']}")
    st.caption("La inscripción se mueve conservando la clase del plan. Si el cambio falla, se mantiene la reserva original.")
    st.caption("El calendario marca los días con horarios de OpenBox. Puedes elegir uno aunque la lista de ese día "
               "todavía no esté abierta: la clase se crea al confirmar.")
    hoy = today_cl()
    bloques = sb.table("blocks").select("start_time,weekdays,active").eq("active", True).execute().data
    dias = openbox_days(bloques, hoy)
    if not dias:
        st.info("No hay horarios de OpenBox activos. Puedes activarlos en Horarios.")
        return
    source_day = datetime.fromisoformat(ses["session_date"]).date()
    siguientes = [d for d, _ in dias if d >= max(source_day, hoy)]
    nueva = class_day_picker(st.container(), "Nueva fecha", dias, f"rf_{enr['id']}", siguientes[0] if siguientes else dias[0][0], hoy)
    with st.spinner('Buscando bloques con cupos…'):
        opciones, reasons = reschedule_options(sb, nueva, ses['id'], enr['student_id'])
    if not opciones:
        if not reasons['active']:
            st.info('No hay horarios activos para ese día de la semana. Puedes activarlos en Horarios.')
        else:
            descriptions = []
            for key, label in [('full', 'completos'), ('cancelled', 'cancelados'), ('current', 'corresponden a la reserva actual'),
                               ('past', 'ya comenzaron'), ('already', 'ya tienen inscrito al alumno')]:
                if reasons[key]:
                    descriptions.append(f"{reasons[key]} {label}")
            st.info('Hay horarios activos, pero ' + '; '.join(descriptions) + '. Elige otra fecha.')
    destino = st.selectbox('Nuevo bloque', opciones, format_func=destination_label, index=None,
        placeholder='Elige un bloque con cupos', key=f"rb_{enr['id']}_{nueva}") if opciones else None
    if destino and not destino['session_id']:
        st.caption('La lista de ese día todavía no está abierta. La clase se creará al confirmar y la reserva quedará guardada.')
    c1, c2 = st.columns(2)
    if c1.button('Volver', width='stretch'):
        st.rerun()
    if c2.button('Confirmar reagendamiento', type='primary', width='stretch', disabled=destino is None):
        try:
            sb.rpc('reschedule_enrollment', {'p_enrollment_id': enr['id'], 'p_block_id': destino['id'], 'p_date': str(nueva)}).execute()
        except Exception as exc:
            message = str(getattr(exc, 'message', ''))
            if getattr(exc, 'code', '') == 'PGRST202':
                st.error('Falta aplicar la actualización de reagendamiento en Supabase: 20261112b_horarios_reagendamiento.sql.')
            elif message:
                st.error(message + ' La reserva original se mantiene.')
            else:
                st.error('No se pudo reagendar. La reserva original se mantiene; vuelve a revisar los cupos.')
            return
        st.session_state['_flash_insc'] = f"{al['full_name']} reagendado al bloque {destino['name']} del {nueva:%d/%m/%Y}."
        st.rerun()


