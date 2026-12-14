import streamlit as st
from lib.auth import db, is_admin
from lib.ui import page_header
from lib.utils import today_cl, hhmm
from lib.activities import available_activities, sessions_on, session_label
from lib.activity_ui import migration_notice
from lib.registration_ui import create_message, review_lists
from lib.registration_style import inject_registration_css
from lib.reservation_actions import dlg_cancelar, dlg_reagendar
from lib.student_usage import classes_left, load_current_plans

if not is_admin():
    st.error("Esta sección está disponible para el administrador.")
    st.stop()
sb = db()


@st.fragment
def enrollment_actions(enrollment, session):
    left, right = st.columns(2)
    if left.button('Reagendar', key=f"rg_{enrollment['id']}"):
        dlg_reagendar(enrollment, session)
    if right.button('Cancelar', key=f"cn_{enrollment['id']}"):
        dlg_cancelar(enrollment, session)


def openbox_roster(dia3):
    if "_flash_insc" in st.session_state:
        st.success(st.session_state.pop("_flash_insc"))
    ses3 = sb.table("block_sessions").select("id,session_date,capacity,blocks(name,start_time,end_time,cancel_days_before,cancel_until)") \
        .eq("session_date", str(dia3)).eq("status", "scheduled").execute().data
    ses3.sort(key=lambda x: x["blocks"]["start_time"])
    if not ses3:
        st.info("La lista de este día todavía no está abierta. Para mover a un alumno a esta fecha usa «Reagendar» en el menú: no necesita que la lista esté abierta.")
    all_enrollments = sb.table("enrollments").select("id,block_session_id,student_id,source,status,refunded,students(full_name,nickname)") \
        .in_("block_session_id", [s["id"] for s in ses3]).order("created_at").execute().data if ses3 else []
    plans = load_current_plans(sb, [e['student_id'] for e in all_enrollments if e['status'] == 'enrolled'], dia3)
    for s3 in ses3:
        enr = [e for e in all_enrollments if e["block_session_id"] == s3["id"]]
        activos = [e for e in enr if e["status"] == "enrolled"]
        with st.expander(f"Bloque {s3['blocks']['name']} · {hhmm(s3['blocks']['start_time'])} · {len(activos)}/{s3['capacity']} inscritos", expanded=bool(activos)):
            if not enr:
                st.caption("Sin inscritos.")
            for e in enr:
                c = st.columns([3, 2, 2.4])
                c[0].write(e["students"]["full_name"] + ("  ·  agregado por profesor" if e["source"] == "teacher" else ""))
                if e["status"] == "cancelled":
                    c[1].caption("Cancelada · " + ("clase devuelta" if e["refunded"] else "clase no devuelta"))
                    continue
                left, tone = classes_left(plans.get(e['student_id'], []), dia3)
                c[1].caption("Inscrito · " + (left if tone == 'ok' else f':orange[{left}]'))
                with c[2]:
                    enrollment_actions(e, s3)



def activity_roster(day, activity):
    sessions = sessions_on(sb, day, activity["id"])
    if not sessions:
        st.info(f"{activity['name']} no tiene clases programadas para esta fecha.")
        return
    ids = [s['id'] for s in sessions]
    enrolled = sb.table('activity_enrollments').select('id,session_id,status,external_name,students(full_name,nickname)') \
        .in_('session_id', ids).order('created_at').execute().data
    for session in sessions:
        people = [e for e in enrolled if e['session_id'] == session['id']]
        active = [e for e in people if e['status'] == 'enrolled']
        with st.expander(f"{session_label(session)} · {len(active)}/{session['capacity']} inscritos", expanded=bool(active)):
            if not people:
                st.caption('Sin inscritos.')
            for person in people:
                name = (person['students'] or {}).get('full_name') or person['external_name']
                a, b = st.columns([4, 1])
                a.write(name + (' · Cancelada' if person['status'] == 'cancelled' else ''))
                if person['status'] == 'enrolled' and b.button('Cancelar', key=f"cancel_registration_{person['id']}"):
                    sb.table('activity_enrollments').update({'status': 'cancelled'}).eq('id', person['id']).execute()
                    st.rerun()
    st.caption('La asistencia se registra por separado en Asistencia, con el nombre del servicio.')


@st.fragment
def roster_selector():
    activities = available_activities(sb)
    choices = [{'id': 'open_box', 'name': 'OpenBox'}] + (activities or [])
    by_id = {activity['id']: activity for activity in choices}
    activity_col, date_col = st.columns([2, 1])
    selected = activity_col.selectbox('Actividad', list(by_id), format_func=lambda key: by_id[key]['name'], key='roster_activity')
    day = date_col.date_input('Fecha', value=today_cl(), key='roster_day')
    if selected == 'open_box':
        openbox_roster(day)
    else:
        activity_roster(day, by_id[selected])
    if activities is None:
        migration_notice()


@st.fragment
def message_section():
    # Cambiar actividad, fecha o cupos actualiza solo esta sección.
    create_message(sb)


inject_registration_css()
page_header('Inscripciones WhatsApp', 'Crea el mensaje, pega las listas respondidas y revisa los inscritos de cada clase')
with st.container(key='registration_toolbar', horizontal=True):
    if st.button('Volver al resumen', icon=':material/arrow_back:', type='tertiary'):
        st.switch_page('views/resumen.py')
    if st.button('Servicios extra y horarios', icon=':material/calendar_month:'):
        st.session_state['services_section'] = 'Horarios'
        st.switch_page('views/servicios.py')
with st.container(key='registration_workspace'):
    section = st.segmented_control('Inscripciones', ['Crear mensaje', 'Pegar listas', 'Inscritos'], default='Crear mensaje', key='registration_section')
    if section == 'Crear mensaje':
        message_section()
    elif section == 'Pegar listas':
        review_lists(sb)
    elif section == 'Inscritos':
        roster_selector()
