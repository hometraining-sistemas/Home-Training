"""Administración de horarios semanales con estados y acciones explícitos."""
from datetime import time
from html import escape

import streamlit as st

from lib.auth import db
from lib.utils import DIAS, dias_txt, hhmm

CSS = """<style>
.st-key-schedule_workspace { padding-top: 12px; }
[class*="st-key-schedule_card_"] { background: #fff; border: 1px solid #dfe3da; border-radius: 14px; padding: 20px; }
.schedule-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; margin-bottom: 8px; }
.schedule-name { color: #1a1c1d; font-size: 17px; font-weight: 700; }
.schedule-state { font-size: 11px; font-weight: 600; padding: 4px 9px; border-radius: 6px; }
.schedule-state.on { background: #edf5df; color: #456916; }
.schedule-state.off { background: #eff1ed; color: #667060; }
.schedule-time { font-size: 20px; font-weight: 600; margin: 0 0 4px; color: #253317; }
.schedule-meta { font-size: 13px; line-height: 1.7; color: #657063; }
</style>"""


def _toggle(table, row_id, key):
    try:
        result = db().table(table).update({'active': bool(st.session_state[key])}).eq('id', row_id).execute()
        if not result.data:
            raise ValueError('El horario no se actualizó')
    except Exception:
        st.session_state[key] = not st.session_state[key]
        st.session_state['_schedule_flash'] = ('error', 'No se pudo cambiar el estado. Vuelve a intentarlo.')
    else:
        active = st.session_state[key]
        st.session_state['_schedule_flash'] = ('success', 'Horario activado para nuevas inscripciones.' if active else 'Horario desactivado. Las reservas existentes se conservan.')


def _flash():
    if '_schedule_flash' in st.session_state:
        tone, message = st.session_state.pop('_schedule_flash')
        getattr(st, tone)(message)


@st.dialog('Horario OpenBox', width='large')
def block_editor(block=None):
    sb = db()
    block = block or {}
    row_id = block.get('id', 'new')
    teachers = sb.table('profiles').select('id,full_name,active').order('full_name').execute().data
    available = [t for t in teachers if t['active'] or t['id'] == block.get('teacher_id')]
    teacher_ids = [None] + [t['id'] for t in available]
    with st.form(f'block_editor_{row_id}'):
        name = st.text_input('Nombre del bloque', value=block.get('name', ''), max_chars=20, placeholder='Ej. G')
        days = st.multiselect('Días de la semana', list(range(1, 8)), default=block.get('weekdays', [1, 2, 3, 4, 5]), format_func=lambda d: DIAS[d - 1])
        a, b, c = st.columns(3)
        start = a.time_input('Desde', value=time.fromisoformat(str(block.get('start_time', '08:00:00'))), step=900)
        end = b.time_input('Hasta', value=time.fromisoformat(str(block.get('end_time', '09:30:00'))), step=900)
        capacity = c.number_input('Cupos habituales', min_value=1, max_value=100, value=int(block.get('capacity', 12)))
        selected_teacher = block.get('teacher_id') if block.get('teacher_id') in teacher_ids else None
        teacher = st.selectbox('Profesor habitual', [None] + available, index=teacher_ids.index(selected_teacher),
            format_func=lambda t: 'Sin asignar' if t is None else t['full_name'] + ('' if t['active'] else ' · inactivo'))
        st.caption('Los cupos y el profesor habitual se aplican al crear nuevas fechas. Para ajustar los cupos de un día ya creado, usa Crear mensaje.')
        st.markdown('**Plazo de cancelación**')
        a, b = st.columns(2)
        days_before = a.number_input('Días antes de la clase', min_value=0, max_value=30, value=int(block.get('cancel_days_before', 1)))
        deadline = b.time_input('Hora límite', value=time.fromisoformat(str(block.get('cancel_until', '19:00:00'))), step=900)
        if st.form_submit_button('Guardar horario' if block else 'Crear horario', type='primary', width='stretch'):
            if not name.strip() or not days or end <= start:
                st.error('Completa el nombre y los días, y elige una hora de término posterior al inicio.')
                return
            values = {'name': name.strip().upper(), 'weekdays': days, 'start_time': start.strftime('%H:%M'),
                      'end_time': end.strftime('%H:%M'), 'capacity': int(capacity), 'teacher_id': teacher['id'] if teacher else None,
                      'cancel_days_before': int(days_before), 'cancel_until': deadline.strftime('%H:%M')}
            try:
                if block:
                    sb.table('blocks').update(values).eq('id', block['id']).execute()
                else:
                    sb.table('blocks').insert(values).execute()
            except Exception:
                st.error('No se pudo guardar el horario. Revisa los datos e inténtalo de nuevo.')
                return
            st.session_state['_schedule_flash'] = ('success', 'Horario guardado.')
            st.rerun()


def openbox_schedule(sb):
    st.markdown(CSS, unsafe_allow_html=True)
    _flash()
    rows = sb.table('blocks').select('*').order('start_time').execute().data
    teachers = sb.table('profiles').select('id,full_name').execute().data
    teacher_names = {t['id']: t['full_name'] for t in teachers}
    st.caption('Activa o desactiva cada horario con su interruptor. El estado se guarda inmediatamente; las reservas existentes se conservan.')
    a, b = st.columns([3, 1], vertical_alignment='bottom')
    filter_state = a.pills('Mostrar', ['Todos', 'Activos', 'Inactivos'], default='Todos', key='blocks_filter') or 'Todos'
    if b.button('Nuevo horario', type='primary', icon=':material/add:', width='stretch'):
        block_editor()
    day = st.selectbox('Filtrar por día', [None] + list(range(1, 8)), format_func=lambda d: 'Todos los días' if d is None else DIAS[d - 1], key='blocks_day')
    shown = [row for row in rows if (day is None or day in row['weekdays']) and
             (filter_state == 'Todos' or row['active'] == (filter_state == 'Activos'))]
    if not shown:
        st.info('No hay horarios con estos filtros.')
    for block in shown:
        with st.container(key=f"schedule_card_{block['id']}", border=True):
            info, actions = st.columns([3, 1], gap='large', vertical_alignment='center')
            state = 'Activo' if block['active'] else 'Inactivo'
            tone = 'on' if block['active'] else 'off'
            info.markdown(f'<div class="schedule-heading"><span class="schedule-name">Bloque {escape(block["name"])}</span><span class="schedule-state {tone}">{state}</span></div>'
                f'<div class="schedule-time">{hhmm(block["start_time"])} – {hhmm(block["end_time"])}</div>'
                f'<div class="schedule-meta">{dias_txt(block["weekdays"])} · {block["capacity"]} cupos · {escape(teacher_names.get(block["teacher_id"], "Sin profesor asignado"))}</div>', unsafe_allow_html=True)
            key = f"block_active_{block['id']}_{block['active']}"
            actions.toggle('Horario activo', value=bool(block['active']), key=key, on_change=_toggle, args=('blocks', block['id'], key))
            if actions.button('Editar horario', key=f"edit_block_{block['id']}", width='stretch'):
                block_editor(block)
    with st.expander('Crear clases para próximas fechas'):
        st.caption('Genera fechas de los horarios activos. Al reagendar, la fecha que falte se crea al confirmar.')
        days = st.slider('Días por generar', 7, 60, 14, key='blocks_generate_days')
        if st.button('Generar clases', key='generate_sessions'):
            count = sb.rpc('generate_block_sessions', {'p_days': days}).execute().data
            st.success(f'{count} clases nuevas creadas.')


@st.dialog('Tramo de personalizados', width='medium')
def slot_editor(slot=None):
    slot = slot or {}
    with st.form(f"slot_editor_{slot.get('id', 'new')}"):
        kind = st.radio('Tipo de horario', ['peak', 'no_peak'], index=0 if slot.get('kind', 'peak') == 'peak' else 1,
                        format_func=lambda k: 'Peak' if k == 'peak' else 'No peak', horizontal=True)
        a, b = st.columns(2)
        start = a.time_input('Desde', value=time.fromisoformat(str(slot.get('start_time', '07:00:00'))), step=900)
        end = b.time_input('Hasta', value=time.fromisoformat(str(slot.get('end_time', '09:00:00'))), step=900)
        if st.form_submit_button('Guardar tramo', type='primary', width='stretch'):
            if end <= start:
                st.error('La hora de término debe ser posterior al inicio.')
                return
            values = {'kind': kind, 'start_time': start.strftime('%H:%M'), 'end_time': end.strftime('%H:%M')}
            if slot:
                db().table('time_slots').update(values).eq('id', slot['id']).execute()
            else:
                db().table('time_slots').insert(values).execute()
            st.session_state['_schedule_flash'] = ('success', 'Tramo guardado.')
            st.rerun()


def personal_schedule(sb):
    st.markdown(CSS, unsafe_allow_html=True)
    _flash()
    st.caption('Tramos usados para programar personalizados y aplicar sus tarifas Peak / No peak.')
    if st.button('Nuevo tramo', type='primary', icon=':material/add:'):
        slot_editor()
    slots = sb.table('time_slots').select('*').order('kind').order('start_time').execute().data
    for slot in slots:
        with st.container(key=f"schedule_card_slot_{slot['id']}", border=True):
            a, b = st.columns([3, 1], vertical_alignment='center')
            state = 'Activo' if slot['active'] else 'Inactivo'
            tone = 'on' if slot['active'] else 'off'
            label = 'Peak' if slot['kind'] == 'peak' else 'No peak'
            a.markdown(f'<div class="schedule-heading"><span class="schedule-name">{label}</span><span class="schedule-state {tone}">{state}</span></div><div class="schedule-time">{hhmm(slot["start_time"])} – {hhmm(slot["end_time"])}</div>', unsafe_allow_html=True)
            key = f"slot_active_{slot['id']}_{slot['active']}"
            b.toggle('Tramo activo', value=bool(slot['active']), key=key, on_change=_toggle, args=('time_slots', slot['id'], key))
            if b.button('Editar tramo', key=f"edit_slot_{slot['id']}", width='stretch'):
                slot_editor(slot)
