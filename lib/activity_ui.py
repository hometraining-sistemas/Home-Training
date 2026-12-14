"""Pantallas compartidas de servicios extra: aviso de migración y asistencia por clase."""
from datetime import datetime

import streamlit as st

from lib.activities import available_activities, sessions_on, session_label, MIGRATION
from lib.auth import current_profile, is_admin
from lib.utils import TZ, today_cl


def migration_notice():
    st.info('OpenBox sigue disponible. Para habilitar servicios extra falta actualizar la base de datos.')
    with st.expander('Configuración pendiente de Supabase'):
        st.caption(f'Ejecuta {MIGRATION} en el SQL Editor de Supabase y vuelve a abrir esta sección.')


def activity_attendance(sb):
    st.subheader('Asistencia de servicios extra')
    if available_activities(sb) is None:
        migration_notice()
        return
    day = st.date_input('Fecha de las clases', value=today_cl(), key='activity_attendance_day')
    sessions = sessions_on(sb, day)
    admin, me = is_admin(), current_profile()['id']
    if not sessions:
        st.info('No hay clases asignadas para esta fecha.')
        return
    session = st.selectbox('Clase', sessions, format_func=session_label, key='activity_attendance_session')
    enrolled = sb.table('activity_enrollments').select('id,external_name,students(full_name,nickname)') \
        .eq('session_id', session['id']).eq('status', 'enrolled').order('created_at').execute().data
    if not enrolled:
        st.info('Esta clase todavía no tiene inscritos. Importa su lista desde Resumen → Inscripciones WhatsApp.')
        return
    attendance = sb.table('activity_attendance').select('enrollment_id,status').in_('enrollment_id', [e['id'] for e in enrolled]).execute().data
    saved = {a['enrollment_id']: a['status'] for a in attendance}
    if '_activity_attendance_flash' in st.session_state:
        st.success(st.session_state.pop('_activity_attendance_flash'))
    st.caption(f"{len(enrolled)}/{session['capacity']} inscritos · {len(saved)} asistencias registradas. Inscribirse no marca asistencia ni descuenta clases de OpenBox.")
    options = ['Pendiente', 'Asistió', 'No asistió']
    status = {'present': 'Asistió', 'absent': 'No asistió'}
    with st.form(f"activity_attendance_form_{session['id']}"):
        changes = []
        for person in enrolled:
            old = saved.get(person['id'])
            name = (person['students'] or {}).get('full_name') or person['external_name']
            a, b = st.columns([3, 2])
            a.write(name)
            value = b.radio('Asistencia', options, index=options.index(status.get(old, 'Pendiente')),
                            key=f"activity_mark_{person['id']}_{old}", horizontal=True, label_visibility='collapsed',
                            disabled=bool(old) and not admin)
            if value != 'Pendiente' and value != status.get(old):
                changes.append({'enrollment_id': person['id'], 'status': 'present' if value == 'Asistió' else 'absent',
                                'recorded_by': me, 'recorded_at': datetime.now(TZ).isoformat()})
        if st.form_submit_button('Guardar asistencia', type='primary'):
            if not changes:
                st.info('No hay cambios por guardar.')
            else:
                # El profesor inserta su primer registro; las correcciones quedan para el admin.
                if admin:
                    sb.table('activity_attendance').upsert(changes, on_conflict='enrollment_id').execute()
                else:
                    sb.table('activity_attendance').insert(changes).execute()
                st.session_state['_activity_attendance_flash'] = 'Asistencia guardada.'
                st.rerun()
