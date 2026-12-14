"""Servicios extra unificados: cada servicio es una actividad con horarios, listas, asistencia y cobro."""
from datetime import time

import streamlit as st

from lib.activities import sessions_on, session_label, weekly_sessions
from lib.payment_dialogs import show_error
from lib.service_billing import MODES, MIGRATION
from lib.utils import DIAS_LARGO, clp, today_cl, student_label

WEEKDAYS = {i + 1: DIAS_LARGO[i] for i in range(7)}


def load_catalog(sb):
    """Todas las actividades con su servicio (o sin precio aún). None si falta la migración."""
    try:
        activities = sb.table('activities').select('id,name,active').order('name').execute().data
        services = sb.table('extra_services').select('id,name,price,price_external,billing_mode,active,activity_id') \
            .not_.is_('activity_id', 'null').execute().data
    except Exception as exc:
        if getattr(exc, 'code', '') in ('PGRST205', '42P01', '42703', 'PGRST204'):
            return None
        raise
    by_activity = {s['activity_id']: s for s in services}
    return [dict(activity_id=a['id'], name=a['name'], active=a['active'], service=by_activity.get(a['id'])) for a in activities]


def missing_migration():
    st.info('Para unificar servicios extra con horarios, listas de WhatsApp y pagos falta actualizar la base de datos.')
    st.caption(f'Ejecuta {MIGRATION} en el SQL Editor de Supabase y vuelve a abrir esta sección.')


def _service_form(sb, key, item=None):
    service = (item or {}).get('service') or {}
    with st.form(key, clear_on_submit=item is None):
        name = st.text_input('Nombre del servicio', value=(item or {}).get('name', ''), placeholder='Ej. Box, Yoga, Recovery', max_chars=80)
        modes = list(MODES)
        mode = st.radio('Cómo se cobra', modes, index=modes.index(service.get('billing_mode', 'monthly')),
                        format_func=lambda m: {'monthly': 'Mensual (una cuota por mes, como OpenBox)',
                                               'per_class': 'Por clase (cada inscripción se cobra)'}[m])
        a, b = st.columns(2)
        price = a.number_input('Precio para alumnos', min_value=0, step=1000, value=int(service.get('price') or 0))
        external = b.number_input('Precio para externos', min_value=0, step=1000,
                                  value=int(service['price_external']) if service.get('price_external') is not None else int(service.get('price') or 0))
        active = st.checkbox('Activo (aparece en mensajes, listas y pagos)', value=(item or {}).get('active', True)) if item else True
        if st.form_submit_button('Guardar servicio' if item else 'Crear servicio', type='primary', width='stretch'):
            if len(name.strip()) < 2:
                st.error('Escribe un nombre para el servicio.')
                return
            try:
                sb.rpc('save_extra_service', dict(p_activity_id=(item or {}).get('activity_id'), p_name=name.strip(), p_price=int(price),
                                                  p_price_external=int(external), p_billing_mode=mode, p_active=bool(active))).execute()
            except Exception as exc:
                show_error(exc)
                return
            st.session_state['_service_flash'] = ('Servicio guardado.' if item else
                                                   f'{name.strip()} creado. Ahora programa sus horarios.')
            st.rerun()


def services_manager(sb, catalog):
    with st.expander('Crear servicio', expanded=not catalog, icon=':material/add:'):
        _service_form(sb, 'service_new')
    if not catalog:
        return
    for item in catalog:
        service = item['service']
        with st.container(border=True):
            a, b = st.columns([3, 2], vertical_alignment='center')
            status = '' if item['active'] else ' · inactivo'
            a.markdown(f"**{item['name']}**{status}")
            if service:
                b.caption(f"{MODES[service['billing_mode']]} · alumnos {clp(service['price'])} · externos "
                          f"{clp(service['price_external'] if service['price_external'] is not None else service['price'])}")
            else:
                b.caption('Sin precio configurado: no aparece en Pagos.')
            with st.expander('Editar precio y cobro' if service else 'Configurar precio'):
                _service_form(sb, 'service_edit_' + item['activity_id'], item)


def service_schedule(sb, catalog, key='svc'):
    active = [i for i in catalog if i['active']]
    if not active:
        st.info('Crea un servicio primero.')
        return
    item = st.selectbox('Servicio', active, format_func=lambda i: i['name'], key=key + '_service')
    teachers = sb.table('profiles').select('id,full_name').eq('active', True).order('full_name').execute().data
    with st.expander('Añadir horarios', expanded=True, icon=':material/event_repeat:'):
        st.caption('Elige uno o varios días y cuántas semanas repetir. Con 1 semana se crea solo esa fecha. '
                   'Puedes volver aquí y añadir más horarios cuando quieras; los que ya existen no se duplican.')
        with st.form(key + '_schedule'):
            a, b = st.columns(2)
            first = a.date_input('Desde', value=today_cl())
            days = b.multiselect('Días de la semana', list(WEEKDAYS), default=[today_cl().isoweekday()], format_func=WEEKDAYS.get)
            a, b, c = st.columns(3)
            hour = a.time_input('Hora de inicio', value=time(19), step=900)
            weeks = b.number_input('Semanas', min_value=1, max_value=52, value=4)
            capacity = c.number_input('Cupos por clase', min_value=1, max_value=100, value=12)
            a, b = st.columns(2)
            duration = a.number_input('Duración en minutos', min_value=15, max_value=480, value=60, step=15)
            teacher = b.selectbox('Profesor', teachers, index=None, format_func=lambda t: t['full_name'])
            rows = weekly_sessions(item['activity_id'], first, hour, int(weeks), int(capacity), int(duration),
                                   teacher['id'] if teacher else None, weekdays=days)
            if st.form_submit_button('Añadir horarios', type='primary', width='stretch'):
                if not days:
                    st.error('Elige al menos un día de la semana.')
                else:
                    try:
                        saved = sb.table('activity_sessions').upsert(rows, on_conflict='activity_id,starts_at', ignore_duplicates=True).execute().data or []
                    except Exception:
                        st.error('No se crearon los horarios. Revisa la conexión y vuelve a intentarlo.')
                    else:
                        repeated = len(rows) - len(saved)
                        st.session_state['_service_flash'] = (f"{len(saved)} clase(s) de {item['name']} añadida(s)"
                            + (f' · {repeated} ya existían' if repeated else '') + '. Crea su mensaje en Inscripciones WhatsApp.')
                        st.rerun()
    day = st.date_input('Ver clases del día', value=today_cl(), key=key + '_day')
    sessions = sessions_on(sb, day, item['activity_id'])
    if not sessions:
        st.caption('No hay clases de este servicio en esa fecha.')
    for session in sessions:
        with st.container(border=True):
            st.write(f"**{session_label(session)}**")
            st.caption(f"{session['capacity']} cupos · {session['duration_minutes']} min · {(session['profiles'] or {}).get('full_name', 'Sin profesor asignado')}")
            confirm = st.checkbox('Confirmar cancelación de esta clase', key=f"{key}_cancel_confirm_{session['id']}")
            if st.button('Cancelar clase', disabled=not confirm, key=f"{key}_cancel_{session['id']}"):
                sb.table('activity_sessions').update({'status': 'cancelled'}).eq('id', session['id']).execute()
                st.rerun()


def manual_enrollment(sb, catalog):
    """Inscribe a alguien que no llegó por WhatsApp, con los mismos controles de cupos y duplicados."""
    active = [i for i in catalog if i['active']]
    if not active:
        st.info('Crea un servicio primero.')
        return
    st.caption('Para quien se inscribe fuera del grupo de WhatsApp. Respeta cupos y no duplica inscritos.')
    item = st.selectbox('Servicio', active, format_func=lambda i: i['name'], key='manual_service')
    day = st.date_input('Fecha de la clase', value=today_cl(), key='manual_day')
    sessions = sessions_on(sb, day, item['activity_id'])
    if not sessions:
        st.info('No hay clases de este servicio en esa fecha. Añade horarios primero.')
        return
    students = sb.table('students').select('id,full_name,nickname').eq('active', True).order('full_name').execute().data
    with st.form('manual_enrollment', clear_on_submit=True):
        session = st.selectbox('Clase', sessions, format_func=session_label)
        student = st.selectbox('Alumno del gimnasio', students, index=None, format_func=student_label)
        external = st.text_input('…o nombre de persona externa', max_chars=120)
        if st.form_submit_button('Inscribir', type='primary', width='stretch'):
            if bool(student) == bool(external.strip()):
                st.error('Elige un alumno o escribe un nombre externo (solo uno).')
                return
            entry = dict(kind='activity', session_id=session['id'], student_id=student['id'] if student else None,
                         name=student['full_name'] if student else external.strip())
            try:
                result = sb.rpc('import_registration_lists', dict(p_text=f"Inscripción manual · {session_label(session)}",
                                                                  p_entries=[entry])).execute().data
            except Exception as exc:
                show_error(exc)
                return
            st.session_state['_service_flash'] = 'Persona inscrita.' if (result or {}).get('inserted') else 'Esa persona ya estaba inscrita en la clase.'
            st.rerun()
