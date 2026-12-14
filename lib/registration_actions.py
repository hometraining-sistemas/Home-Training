"""Acciones de reserva separadas de la identificación del alumno."""
from uuid import uuid4

import streamlit as st

from lib.auth import db
from lib.activities import sessions_on, session_label
from lib.schedule import reschedule_options, destination_label
from lib.utils import today_cl, hhmm
from lib.whatsapp import norm
from lib.reservation_actions import dlg_cancelar, dlg_reagendar


def set_omitted(key, omitted):
    st.session_state[key + '_omit'] = omitted


def saved_reservations(row):
    """Reservas activas del alumno de esta fila, con su clase y fecha."""
    selected = row['selected']
    if selected in (None, '__new__', '__skip__'):
        return []
    external = selected == '__external__'
    result = []
    for enrollment in row.get('records', []):
        if not enrollment.get('id') or enrollment.get('status') != 'enrolled':
            continue
        same = (enrollment.get('student_id') is None and norm(enrollment.get('external_name') or '') == norm(row['name'])) if external else enrollment.get('student_id') == selected
        if not same:
            continue
        sid = enrollment.get('block_session_id') or enrollment.get('session_id')
        session = row.get('day_sessions', {}).get(sid)
        if session:
            result.append(dict(enrollment=enrollment, session=session))
    return result


def ensure_openbox_session(sb, block, day):
    """Prepara solo la clase de destino; la reserva se guardará al confirmar la lista."""
    query = lambda: sb.table('block_sessions').select('id,capacity,status,blocks(name,start_time,end_time,active)') \
        .eq('block_id', block['id']).eq('session_date', str(day)).execute().data
    rows = query()
    if not rows:
        try:
            sb.table('block_sessions').insert({'block_id': block['id'], 'session_date': str(day),
                'capacity': block['capacity'], 'teacher_id': block.get('teacher_id')}).execute()
        except Exception as exc:
            if getattr(exc, 'code', '') != '23505':
                raise
        rows = query()
    if not rows or rows[0]['status'] != 'scheduled' or not rows[0]['blocks'].get('active', True):
        raise ValueError('La clase ya no está disponible.')
    return rows[0]


@st.dialog('Cambiar fecha o bloque de esta lista', width='medium')
def draft_calendar(row):
    sb = db()
    st.write(f"**{row.get('person_name', row['name'])}**")
    st.caption('Este cambio prepara la reserva de la lista. Se guardará al confirmar las inscripciones.')
    day = st.date_input('Nueva fecha', value=max(row['day'], today_cl()), min_value=today_cl(), key=row['key'] + '_calendar_day')
    if row['kind'] == 'open_box':
        with st.spinner('Buscando horarios disponibles…'):
            options, _ = reschedule_options(sb, day, row['session']['id'] if row['session'] else '', row['selected'])
        selected = st.selectbox('Nuevo bloque', options, index=None, format_func=destination_label,
                               placeholder='Elige el nuevo bloque', key=row['key'] + f'_calendar_block_{day}') if options else None
    else:
        options = sessions_on(sb, day, row['activity_id'])
        selected = st.selectbox('Clase', options, index=None, format_func=session_label,
                               placeholder='Elige la nueva clase', key=row['key'] + f'_calendar_class_{day}') if options else None
    if not options:
        st.info('No hay clases con cupos disponibles para esa fecha. Elige otra fecha o programa una clase en Horarios.')
    if st.button('Aplicar cambio a esta lista', type='primary', width='stretch', disabled=selected is None):
        try:
            session = ensure_openbox_session(sb, selected, day) if row['kind'] == 'open_box' else selected
        except Exception:
            st.error('No se pudo preparar la clase. Revisa su disponibilidad y vuelve a intentarlo.')
            return
        st.session_state[row['key'] + '_reservation_override'] = {'day': day, 'session_id': session['id'], 'revision': uuid4().hex}
        st.session_state[row['key'] + '_block_choice'] = session
        st.session_state['_registration_flash'] = 'Fecha y bloque actualizados en la lista. Confirma las inscripciones para guardar la reserva.'
        st.rerun()


@st.dialog('Cancelar reserva de actividad', width='medium')
def cancel_activity(enrollment, row):
    st.write(f"**{row.get('person_name', row['name'])}** · {row['activity_name']} · {row['day']:%d/%m/%Y}")
    st.caption('Se cancelará esta reserva guardada de la actividad.')
    if st.button('Confirmar cancelación', type='primary', width='stretch'):
        db().table('activity_enrollments').update({'status': 'cancelled'}).eq('id', enrollment['id']).execute()
        st.session_state['_registration_flash'] = 'Reserva cancelada.'
        st.rerun()


def booking_actions(row):
    reservations = saved_reservations(row)
    current = next((item for item in reservations if row['session'] and item['session']['id'] == row['session']['id']), None)
    previous = [item for item in reservations if not row['session'] or item['session']['id'] != row['session']['id']]
    unique = row['key']
    if current:
        st.caption('Esta reserva ya está guardada.')
        if st.button('Cancelar esta reserva', key=unique + '_cancel_current', width='stretch'):
            if row['kind'] == 'open_box':
                dlg_cancelar(current['enrollment'], current['session'])
            else:
                cancel_activity(current['enrollment'], row)
        if row['kind'] == 'open_box' and st.button('Reagendar esta reserva', key=unique + '_reschedule_current', width='stretch'):
            dlg_reagendar(current['enrollment'], current['session'])
    else:
        st.caption('Esta reserva está cancelada. Puedes preparar otra fecha.' if row['state'] == 'cancelled' else 'Reserva de esta lista: se guarda al confirmar las inscripciones.')
        omitted = row.get('omitted', False) or row['state'] == 'omitted'
        st.button('Restaurar en la lista' if omitted else 'Descartar esta reserva', key=unique + '_discard',
            on_click=set_omitted, args=(unique, not omitted), width='stretch')
        if row['kind'] == 'open_box':
            options = row['sessions']
            index = next((i for i, item in enumerate(options) if row['session'] and item['id'] == row['session']['id']), None)
            st.selectbox('Bloque de esta reserva', options, index=index,
                format_func=lambda session: f"Bloque {session['blocks']['name']} · {hhmm(session['blocks']['start_time'])}", key=unique + '_block')
        if st.button('Cambiar fecha o bloque', key=unique + '_calendar', width='stretch', disabled=row['selected'] is None or omitted):
            draft_calendar(row)
    if previous and row['kind'] == 'open_box':
        st.divider()
        st.markdown('**Otras reservas del mismo día**')
        def label(item):
            block = item['session']['blocks']
            return f"Bloque {block['name']} · {hhmm(block['start_time'])} · {row['day']:%d/%m/%Y}"
        target = st.selectbox('Reserva anterior', previous, index=0 if len(previous) == 1 else None,
                              format_func=label, key=unique + '_previous')
        if st.button('Cancelar reserva anterior', key=unique + '_cancel_previous', width='stretch', disabled=target is None):
            dlg_cancelar(target['enrollment'], target['session'])
