"""Un único flujo de mensajes y revisión para OpenBox y otras actividades."""
from collections import Counter
from datetime import datetime, timedelta
from html import escape

import streamlit as st

from lib.activities import available_activities, sessions_on, session_label, save_session_capacities, upcoming_class_days
from lib.activity_ui import migration_notice
from lib.class_calendar import class_day_picker, openbox_days
from lib.registration_review import classify_rows, review_priority
from lib.registration_actions import booking_actions
from lib.student_usage import classes_left, load_current_plans, plan_status
from lib.utils import today_cl, hhmm, fecha_corta, TZ, DIAS_LARGO
from lib.whatsapp import build_message, build_activity_message, parse_lists, match, norm, rank_students

SKIP, NEW, EXTERNAL = '__skip__', '__new__', '__external__'


def blocks_for_day(sb, day):
    rows = sb.table('blocks').select('*').eq('active', True).order('start_time').execute().data
    return [b for b in rows if day.isoweekday() in b['weekdays']]


def open_sessions(sb, day):
    rows = sb.table('block_sessions').select('id,capacity,blocks(name,start_time,end_time,active)') \
        .eq('session_date', str(day)).eq('status', 'scheduled').execute().data
    return [s for s in rows if s['blocks'].get('active', True)]


def ensure_day_sessions(sb, day, blocks):
    """Crea las clases que falten para los bloques activos del día y devuelve todas.

    Una reserva reagendada puede haber creado solo su bloque; la lista del día debe incluir todos.
    """
    existing = sb.table('block_sessions').select('block_id').eq('session_date', str(day)).execute().data
    ids = {s['block_id'] for s in existing}
    rows = [{'block_id': b['id'], 'session_date': str(day), 'capacity': b['capacity'], 'teacher_id': b.get('teacher_id')}
            for b in blocks if b['id'] not in ids]
    for row in rows:
        try:
            sb.table('block_sessions').insert(row).execute()
        except Exception as exc:
            if getattr(exc, 'code', '') != '23505':  # otra persona la creó al mismo tiempo
                raise
    return open_sessions(sb, day)


def _instant(value):
    """Fecha y hora comparables aunque vengan escritas de forma distinta."""
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return str(value)


def enrolled_names(sb, session_ids):
    """{session_id: [nombres]} de quienes ya tienen reserva, en el orden en que reservaron.

    Las reservas que vienen de un reagendamiento se marcan «(Recuperada)». Se reconocen porque el
    reagendamiento cancela la reserva anterior y crea la nueva en la misma operación: la hora de
    cancelación de la anterior es igual a la hora de creación de la nueva.
    """
    if not session_ids:
        return {}
    rows = sb.table('enrollments').select('block_session_id,student_id,created_at,students(full_name,nickname)') \
        .in_('block_session_id', session_ids).eq('status', 'enrolled').order('created_at').execute().data
    moved = set()
    stamps = [row['created_at'] for row in rows if row.get('created_at')]
    if stamps:
        previous = sb.table('enrollments').select('student_id,cancelled_at').eq('status', 'cancelled') \
            .in_('student_id', list({row['student_id'] for row in rows})).execute().data
        moved = {(row['student_id'], _instant(row.get('cancelled_at'))) for row in previous if row.get('cancelled_at')}
    out = {}
    for row in rows:
        student = row.get('students') or {}
        name = student.get('full_name') or student.get('nickname') or 'Reservado'
        if (row.get('student_id'), _instant(row.get('created_at'))) in moved:
            name += ' (Recuperada)'
        out.setdefault(row['block_session_id'], []).append(name)
    return out


def _capacity_editor(sb, kind, sessions, day):
    with st.container(border=True, key='registration_capacity_editor'):
        st.markdown('<div class="reg-eyebrow">CONFIGURACIÓN DEL DÍA</div><h3 class="reg-section-title">Cupos por clase</h3>', unsafe_allow_html=True)
        st.caption('Ajusta cuántas personas podrán anotarse. El cambio se aplica solo a esta fecha.')
        with st.form('registration_capacities', border=False):
            values = {}
            for session in sessions:
                if kind == 'open_box':
                    title = 'Bloque ' + session['blocks']['name']
                    subtitle = f"{hhmm(session['blocks']['start_time'])} – {hhmm(session['blocks']['end_time'])}"
                else:
                    title = session['activities']['name']
                    subtitle = session_label(session).split(' · ')[-1]
                left, right = st.columns([2, 1], vertical_alignment='center')
                left.markdown(f'<div class="reg-capacity-name">{escape(title)}</div><div class="reg-muted">{escape(subtitle)}</div>', unsafe_allow_html=True)
                values[session['id']] = int(right.number_input(f'Cupos de {title}', min_value=1, max_value=100,
                    value=int(session['capacity']), key=f"capacity_{kind}_{day}_{session['id']}_{session['capacity']}", label_visibility='collapsed'))
            st.caption('Guarda los cupos para actualizar el mensaje de la derecha.')
            if st.form_submit_button('Actualizar cupos y mensaje', type='primary', icon=':material/check:', width='stretch'):
                saved, error = save_session_capacities(sb, kind, sessions, values)
                if error:
                    st.session_state['_capacity_flash'] = ('warning', f'{len(saved)} clase(s) actualizada(s). ' + error if saved else error)
                else:
                    st.session_state['_capacity_flash'] = ('success', 'Cupos guardados. El mensaje ya está actualizado.')
                st.rerun()


def create_message(sb):
    activities = available_activities(sb)
    kinds = [{'id': 'open_box', 'name': 'OpenBox'}] + (activities or [])
    with st.container(border=True, key='registration_message_settings'):
        st.markdown('<div class="reg-eyebrow">1 · ELIGE LAS CLASES</div>', unsafe_allow_html=True)
        a, b = st.columns([2, 1])
        activity = a.selectbox('Actividad', kinds, format_func=lambda a: a['name'], key='message_activity')
        kind = 'open_box' if activity['id'] == 'open_box' else 'activity'
        if kind == 'open_box':
            all_blocks = sb.table('blocks').select('*').eq('active', True).order('start_time').execute().data
            class_days = openbox_days(all_blocks, today_cl())
            if not class_days:
                st.info('No hay bloques OpenBox activos. Revísalos en Horarios → OpenBox.')
                return
            # La lista se suele enviar el día anterior: por defecto, el próximo día con clases después de hoy.
            later = [i for i, (d, _) in enumerate(class_days) if d > today_cl()]
            default = class_days[later[0] if later else 0][0]
            day = class_day_picker(b, 'Fecha de la clase', class_days, 'message_day_open_box', default, today_cl())
        else:
            class_days = upcoming_class_days(sb, activity['id'], today_cl())
            if not class_days:
                st.info(f"{activity['name']} no tiene clases próximas. Añádelas en Servicios extra → Horarios.")
                return
            day = class_day_picker(b, 'Fecha de la clase', class_days, f"message_day_{activity['id']}", class_days[0][0], today_cl())
        if kind == 'open_box':
            blocks = blocks_for_day(sb, day)
            if not blocks:
                st.info('No hay bloques OpenBox programados ese día.')
                return
            sessions = ensure_day_sessions(sb, day, blocks)
            if not sessions:
                st.info('No se pudieron preparar los bloques de esta fecha. Recarga la página e inténtalo de nuevo.')
                return
            sessions.sort(key=lambda s: s['blocks']['start_time'])
            by_id = {s['id']: s for s in sessions}
            selected = st.multiselect('Bloques para incluir', list(by_id), default=list(by_id),
                format_func=lambda sid: f"Bloque {by_id[sid]['blocks']['name']} · {hhmm(by_id[sid]['blocks']['start_time'])}", key=f'message_blocks_{day}')
        else:
            sessions = sessions_on(sb, day, activity['id'])
            if not sessions:
                st.info('No hay clases de esta actividad en la fecha elegida. Añádelas en Servicios extra → Horarios.')
                return
            by_id = {s['id']: s for s in sessions}
            selected = st.multiselect('Clases para incluir', list(by_id), default=list(by_id),
                format_func=lambda sid: session_label(by_id[sid]), key=f"message_classes_{activity['id']}_{day}")
    if not selected:
        st.info('Selecciona al menos una clase para crear el mensaje.')
        return
    chosen = [by_id[sid] for sid in selected]
    if '_capacity_flash' in st.session_state:
        tone, message = st.session_state.pop('_capacity_flash')
        getattr(st, tone)(message)
    editor, preview = st.columns([1, 1.35], gap='large')
    with editor:
        _capacity_editor(sb, kind, chosen, day)
    if kind == 'open_box':
        taken = enrolled_names(sb, [s['id'] for s in chosen])
        message = build_message(day, [{**s['blocks'], 'capacity': s['capacity'], 'taken': taken.get(s['id'], [])} for s in chosen])
        if any(taken.values()):
            st.caption('Las personas que ya tienen reserva ese día aparecen primero en su bloque y ocupan su cupo. «(Recuperada)» indica que esa reserva se movió desde otro día u horario.')
    else:
        message = '\n\n'.join(build_activity_message(activity['name'], datetime.fromisoformat(s['starts_at'].replace('Z', '+00:00')).astimezone(TZ), s['capacity']) for s in chosen)
    with preview, st.container(border=True, key='registration_message_preview'):
        st.markdown('<div class="reg-eyebrow">2 · COPIA Y ENVÍA</div><h3 class="reg-section-title">Mensaje para WhatsApp</h3>', unsafe_allow_html=True)
        st.caption('Usa el botón de copiar en la esquina del mensaje y pégalo en tu grupo.')
        st.code(message, language=None, height=440, wrap_lines=True)
        st.caption('Cuando respondan, vuelve a «Pegar listas». Conserva la actividad, fecha y horario del encabezado.')
    if activities is None:
        migration_notice()


def _analyze_registration():
    text = st.session_state.get('registration_text', '')
    if text.strip():
        st.session_state['registration_source'] = text
        st.session_state.pop('_registration_input_error', None)
    else:
        st.session_state['_registration_input_error'] = 'Pega el mensaje de WhatsApp antes de analizarlo.'


def _student_option(value, students):
    if value == SKIP:
        return 'Omitir esta persona'
    if value == NEW:
        return 'Crear alumno nuevo'
    if value == EXTERNAL:
        return 'Inscribir como persona externa'
    student = students[value]
    nickname = student.get('nickname') or ''
    return student['full_name'] + (f' · {nickname}' if norm(nickname) != norm(student['full_name']) else '')


def _row_controls(row, students):
    # La identificación no contiene operaciones sobre las reservas.
    options = [value for value in row['options'] if value != SKIP]
    st.selectbox('Alumno', options,
        index=options.index(row['selected']) if row['selected'] in options else None,
        format_func=lambda value: _student_option(value, students),
        placeholder='Selecciona a quién corresponde', key=row['key'] + '_person')


def _left_badge(row):
    """Barra con las clases que le quedan (como en la ficha del alumno) o el aviso del plan."""
    plan = row.get('plan')
    if not plan:
        return ''
    if plan['kind'] in ('ok', 'empty'):
        pct = round(100 * plan['left'] / plan['total']) if plan['total'] else 0
        tone = 'warn' if plan['kind'] == 'empty' or plan['left'] <= 2 else ''
        return (f'<span class="reg-plan {tone}" title="{escape(plan["text"])}"><span class="reg-plan-n">{plan["left"]}/{plan["total"]}</span>'
                f'<span class="reg-bar"><i style="width:{pct}%"></i></span><span class="reg-plan-u">usadas: {plan["used"]}</span></span>')
    tone = 'ok' if plan['kind'] == 'unlimited' else 'warn'
    return f'<span class="reg-left reg-left-{tone}">{escape(plan["text"])}</span>'


def _render_review_row(row, students):
    pending, conflict = row['state'] == 'pending', row.get('conflict')
    tone = 'pending' if pending else ('duplicate' if conflict else 'ready')
    with st.container(border=True, key=f"registration_person_{row['group']}_{row['position']}"):
        st.markdown(f'<span class="reg-row-{tone}" aria-hidden="true"></span>', unsafe_allow_html=True)
        info, controls = st.columns([3.5, 2], gap='small', vertical_alignment='center')
        state_label = {'pending': 'Por identificar' if row['selected'] is None else 'Revisar bloque',
                       'ready': 'Listo', 'already': 'Ya inscrito', 'repeated': 'Repetido',
                       'omitted': 'Descartado de la lista', 'cancelled': 'Cancelado'}[row['state']]
        selected_student = students.get(row['selected'])
        name = selected_student['full_name'] if selected_student else row.get('person_name', row['name'])
        context = f"{row['activity_name']} · {fecha_corta(row['day'])} · {row['block_label']}"
        if norm(name) != norm(row['name']):
            context += ' · En WhatsApp: ' + row['name']
        info.markdown(f'<div class="reg-compact-person"><strong>{escape(name)}</strong><span class="reg-inline-state">{state_label}</span>{_left_badge(row)}</div><div class="reg-compact-context">{escape(context)}</div>', unsafe_allow_html=True)
        with controls.container(key=f"registration_row_buttons_{row['group']}_{row['position']}"):
            edit, action = st.columns(2, gap='small')
            with edit.popover('Editar', icon=':material/edit:', use_container_width=True):
                st.markdown('**Identificar alumno**')
                st.caption('Nombre en WhatsApp: ' + row['name'])
                _row_controls(row, students)
            with action.container(key=f"registration_booking_actions_{row['group']}_{row['position']}"):
                with st.popover('Acciones', icon=':material/more_horiz:', use_container_width=True):
                    st.markdown('**Acciones de reserva**')
                    booking_actions(row)
        if conflict:
            st.warning(f"Aparece en más de un bloque el {row['day']:%d/%m/%Y}: " + '; '.join(conflict['blocks']) + '. Revisa si debe mantener ambas reservas.')


STATE_PILLS = {'ready': ('Nueva', 'new'), 'already': ('Ya inscrito', 'done'), 'repeated': ('Repetido en la lista', 'muted'),
               'omitted': ('No se inscribirá', 'muted'), 'cancelled': ('Reserva cancelada', 'muted'), 'pending': ('Por identificar', 'warn')}


def _render_pending_row(row, students):
    with st.container(key=f"registration_person_{row['group']}_{row['position']}"):
        st.markdown('<span class="reg-row-pending" aria-hidden="true"></span>', unsafe_allow_html=True)
        info, choose, more = st.columns([2.2, 2.4, 1], gap='small', vertical_alignment='center')
        hint = 'Falta elegir el bloque en «Más»' if row['selected'] is not None and row['session'] is None else ''
        info.markdown(f'<div class="reg-wa">En WhatsApp escribió</div><div class="reg-wa-name">«{escape(row["name"])}»</div>'
                      f'<div class="reg-compact-context">{escape(row["activity_name"])} · {escape(fecha_corta(row["day"]))} · {escape(row["block_label"])}</div>'
                      + (f'<div class="reg-hint">{hint}</div>' if hint else ''), unsafe_allow_html=True)
        with choose:
            _row_controls(row, students)
        with more.popover('Más', use_container_width=True):
            st.markdown('**Opciones de esta reserva**')
            booking_actions(row)


def _render_listed_row(row, students, position):
    label, tone = STATE_PILLS[row['state']]
    selected_student = students.get(row['selected'])
    name = selected_student['full_name'] if selected_student else row.get('person_name', row['name'])
    extra = ' · En WhatsApp: ' + row['name'] if norm(name) != norm(row['name']) else ''
    with st.container(key=f"registration_person_{row['group']}_{row['position']}"):
        st.markdown(f'<span class="reg-row-{"duplicate" if row.get("conflict") else "ready"}" aria-hidden="true"></span>', unsafe_allow_html=True)
        info, more = st.columns([5, 1], gap='small', vertical_alignment='center')
        info.markdown(f'<div class="reg-line reg-line-{tone}"><span class="reg-num">{position}</span><strong>{escape(name)}</strong>'
                      f'<span class="reg-pill reg-pill-{tone}">{label}</span>{_left_badge(row)}'
                      f'<span class="reg-line-extra">{escape(extra)}</span></div>', unsafe_allow_html=True)
        with more.popover('Cambiar', use_container_width=True):
            st.markdown('**Alumno**')
            st.caption('Nombre en WhatsApp: ' + row['name'])
            _row_controls(row, students)
            st.divider()
            st.markdown('**Reserva**')
            booking_actions(row)
        if row.get('conflict'):
            st.warning(f"Aparece en más de un bloque el {row['day']:%d/%m/%Y}: " + '; '.join(row['conflict']['blocks'])
                       + '. Revisa si debe mantener ambas reservas.')


def _day_context(sb, day):
    day_sessions = sb.table('block_sessions').select('id,block_id,session_date,capacity,status,blocks(name,start_time,end_time,active,cancel_days_before,cancel_until)').eq('session_date', str(day)).eq('status', 'scheduled').execute().data
    ids = [session['id'] for session in day_sessions]
    records = sb.table('enrollments').select('id,block_session_id,student_id,status,refunded,student_plan_id,source,students(full_name,nickname)').in_('block_session_id', ids).execute().data if ids else []
    return day_sessions, records


@st.fragment
def review_lists(sb):
    if '_registration_flash' in st.session_state:
        st.success(st.session_state.pop('_registration_flash'))
    source = st.session_state.get('registration_source', '')
    with st.expander('1 · Mensaje de WhatsApp' if not source else 'Editar el mensaje pegado', expanded=not bool(source)):
        with st.form('registration_paste', border=False, enter_to_submit=False):
            st.caption('Pega una o varias listas completas. Después pulsa Analizar listas para revisar los nombres.')
            st.text_area('Pega aquí tus listas de WhatsApp', value=source, height=170, key='registration_text',
                placeholder='Copia tus listas respondidas de WhatsApp y pégalas aquí.')
            st.form_submit_button('Analizar listas', type='primary', icon=':material/auto_awesome:',
                width='stretch', on_click=_analyze_registration)
        if error := st.session_state.pop('_registration_input_error', None):
            st.warning(error)
    if not source:
        st.markdown('<div class="reg-empty"><span class="reg-empty-icon">↗</span><h3>De WhatsApp a tu lista de clase</h3><p>Pega el mensaje respondido y pulsa <b>Analizar listas</b>.<br>Podrás revisar cada nombre antes de guardar.</p></div>', unsafe_allow_html=True)
        return
    blocks = sb.table('blocks').select('name,start_time').eq('active', True).execute().data
    readings = parse_lists(source, {hhmm(b['start_time']): b['name'] for b in blocks}, {b['name'] for b in blocks}, today_cl())
    if not readings:
        st.warning('No encontramos nombres. Abre «Editar el mensaje pegado» y revisa que la lista tenga nombres junto a los números.')
        return
    activities = available_activities(sb)
    students = sb.table('students').select('id,full_name,nickname').eq('active', True).order('full_name').execute().data
    by_id = {student['id']: student for student in students}
    st.markdown('<div class="reg-eyebrow">RESULTADO DEL ANÁLISIS</div>', unsafe_allow_html=True)
    summary = st.empty()
    actions = st.container(key='registration_actions')
    rows, existing_openbox, unresolved, discarded = [], [], [], []
    session_counts, capacities = {}, {}
    missing_metadata = 0
    review_box = st.container()
    detected_box = st.container(key='registration_detected')
    with detected_box:
        st.markdown(f'<div class="reg-detected-title">Listas detectadas · {len(readings)}</div>', unsafe_allow_html=True)
        st.caption('Actividad y fecha que se leyeron del mensaje. Usa «Corregir» si alguna no es la correcta.')
        for group_index, group in enumerate(readings):
            prefix = f"registration_{group_index}_{group['fingerprint'][:16]}"
            choices = [{'id': 'open_box', 'name': 'OpenBox'}] + (activities or [])
            matches = [i for i, choice in enumerate(choices) if norm(choice['name']) == norm(group['activity'] or '')]
            detected = 0 if group['kind'] == 'open_box' else (matches[0] if len(matches) == 1 else None)
            shown_activity = st.session_state.get(prefix + '_activity', choices[detected] if detected is not None else None)
            shown_day = st.session_state.get(prefix + '_date', group['date'])
            complete = bool(shown_activity and shown_day)
            with st.container(key=f'registration_list_{group_index}'):
                info, fix = st.columns([4, 1.2], vertical_alignment='center')
                when = f"{DIAS_LARGO[shown_day.weekday()].capitalize()} {shown_day:%d/%m/%Y}" if shown_day else 'Fecha por confirmar'
                info.markdown(f'<div class="reg-list-line"><span class="reg-list-icon{"" if complete else " warn"}">{"✓" if complete else "!"}</span>'
                              f'<b>{escape(shown_activity["name"] if shown_activity else "Actividad por confirmar")}</b>'
                              f'<span>{escape(when)} · {len(group["entries"])} nombre{"s" if len(group["entries"]) != 1 else ""}</span></div>',
                              unsafe_allow_html=True)
                editor = fix.popover('Corregir', use_container_width=True) if complete else st.container()
                with editor:
                    a, b = st.columns([2, 1])
                    activity = a.selectbox('Actividad', choices, index=detected, format_func=lambda choice: choice['name'], key=prefix + '_activity', placeholder='Elige la actividad')
                    day = b.date_input('Fecha de la clase', value=group['date'], key=prefix + '_date')
            if not activity or not day:
                missing_metadata += len(group['entries'])
                unresolved.append('Confirma la actividad y la fecha en «Listas detectadas», al final de la página.')
                continue
            kind = 'open_box' if activity['id'] == 'open_box' else 'activity'
            target = None
            if kind == 'open_box':
                sessions = sorted(open_sessions(sb, day), key=lambda session: session['blocks']['start_time'])
            else:
                sessions = sessions_on(sb, day, activity['id']) if activities is not None else []
                exact = [i for i, session in enumerate(sessions) if datetime.fromisoformat(session['starts_at'].replace('Z', '+00:00')).astimezone(TZ).strftime('%H:%M') == group['time']]
                target = st.selectbox('Clase y horario', sessions, index=exact[0] if len(exact) == 1 else None,
                    format_func=session_label, key=prefix + '_session', placeholder='Confirma la clase y hora') if sessions else None
            if not sessions or (kind == 'activity' and not target):
                missing_metadata += len(group['entries'])
                unresolved.append('Revisa la clase y el horario en «Listas detectadas», al final de la página.')
                st.warning('Confirma la clase y su horario.' if sessions else 'No hay clases disponibles en esa fecha. Revisa la fecha o programa la clase.')
                continue
            if kind == 'open_box':
                day_sessions, existing = _day_context(sb, day)
                labels = {session['id']: f"Bloque {session['blocks']['name']} · {hhmm(session['blocks']['start_time'])}" for session in day_sessions}
                existing_openbox.extend(dict(day=day, identity=record['student_id'], session_id=record['block_session_id'],
                    block=labels[record['block_session_id']], status=record['status']) for record in existing)
            else:
                day_sessions = sessions
                existing = sb.table('activity_enrollments').select('id,session_id,student_id,external_name,status').in_('session_id', [session['id'] for session in sessions]).execute().data
            existing_keys = {}
            for record in existing:
                sid = record.get('session_id') or record['block_session_id']
                identity = record['student_id'] or 'external:' + norm(record.get('external_name') or '')
                existing_keys[(sid, identity)] = record['status']
                if record['status'] == 'enrolled':
                    session_counts.setdefault(sid, set()).add(identity)
            for session in sessions:
                capacities[session['id']] = session['capacity']
            for position, entry in enumerate(group['entries']):
                key = prefix + f'_{position}'
                found = match(entry['name'], students)
                ranked = rank_students(entry['name'], students)
                candidate_set = {student['id'] for student in found['candidates']}
                options = [student['id'] for student in ranked if student['id'] in candidate_set] + [student['id'] for student in ranked if student['id'] not in candidate_set] + [SKIP, NEW if kind == 'open_box' else EXTERNAL]
                default = options[0] if found['status'] in ('exact', 'match') else None
                selected = st.session_state.get(key + '_person', default)
                omitted = st.session_state.get(key + '_omit', selected == SKIP)
                if selected == SKIP or selected not in options:
                    selected = None
                override = st.session_state.get(key + '_reservation_override')
                row_day = override['day'] if override else day
                row_existing, row_day_sessions = existing, day_sessions
                row_sessions = sessions
                row_existing_keys = existing_keys
                if override and row_day != day:
                    if kind == 'open_box':
                        row_day_sessions, row_existing = _day_context(sb, row_day)
                        row_sessions = [item for item in row_day_sessions if item['blocks'].get('active', True)]
                        override_labels = {item['id']: f"Bloque {item['blocks']['name']} · {hhmm(item['blocks']['start_time'])}" for item in row_day_sessions}
                        existing_openbox.extend(dict(day=row_day, identity=record['student_id'], session_id=record['block_session_id'],
                            block=override_labels[record['block_session_id']], status=record['status']) for record in row_existing)
                    else:
                        row_sessions = sessions_on(sb, row_day, activity['id'])
                        row_day_sessions = row_sessions
                        row_existing = sb.table('activity_enrollments').select('id,session_id,student_id,external_name,status').in_('session_id', [item['id'] for item in row_sessions]).execute().data if row_sessions else []
                    row_existing_keys = {}
                    for record in row_existing:
                        sid = record.get('session_id') or record['block_session_id']
                        identity = record['student_id'] or 'external:' + norm(record.get('external_name') or '')
                        row_existing_keys[(sid, identity)] = record['status']
                        if record['status'] == 'enrolled':
                            session_counts.setdefault(sid, set()).add(identity)
                    for item in row_sessions:
                        capacities[item['id']] = item['capacity']
                if kind == 'open_box':
                    matched = [item for item in row_sessions if norm(item['blocks']['name']) == norm(entry['block'] or '')]
                    default_session = matched[0] if len(matched) == 1 else None
                    if override:
                        default_session = next((item for item in row_sessions if item['id'] == override['session_id']), None)
                    revision = override.get('revision', (row_day, override['session_id'])) if override else None
                    if override and st.session_state.get(key + '_applied_override') != revision:
                        # El cambio explícito de fecha prevalece sobre el widget de la fecha anterior.
                        st.session_state[key + '_block'] = default_session
                        st.session_state[key + '_applied_override'] = revision
                    stored = st.session_state.get(key + '_block', st.session_state.get(key + '_block_choice', default_session))
                    st.session_state[key + '_block_choice'] = stored
                    session = next((item for item in row_sessions if stored and item['id'] == stored['id']), None)
                    block_label = f"Bloque {session['blocks']['name']} · {hhmm(session['blocks']['start_time'])}" if session else 'Bloque por confirmar'
                else:
                    session = next((item for item in row_sessions if item['id'] == override['session_id']), None) if override else target
                    block_label = datetime.fromisoformat(session['starts_at'].replace('Z', '+00:00')).astimezone(TZ).strftime('%H:%M') if session else 'Clase por confirmar'
                rows.append(dict(key=key, group=group_index, position=position, name=entry['name'], selected=selected, omitted=omitted,
                    session=session, sessions=row_sessions, options=options, kind=kind, day=row_day, existing=row_existing_keys,
                    records=row_existing, day_sessions={item['id']: item for item in row_day_sessions}, activity_id=activity['id'],
                    block_label=block_label, activity_name=activity['name']))
            discarded.extend(group['ignored'])
    all_rows, counts, conflicts = classify_rows(rows, existing_openbox, by_id)
    # Clases OpenBox que le quedan a cada alumno identificado, para la fecha de su clase.
    known = [row for row in rows if row['kind'] == 'open_box' and row['selected'] in by_id]
    if known:
        plans = load_current_plans(sb, [row['selected'] for row in known], min(row['day'] for row in known))
        for row in known:
            row['left'] = classes_left(plans.get(row['selected'], []), row['day'])
            row['plan'] = plan_status(plans.get(row['selected'], []), row['day'])
    pending_people = counts['pending'] + missing_metadata
    if counts['pending']:
        unresolved.append('Para confirmar, termina el paso 1: falta identificar nombres o elegir su bloque.')
    with review_box:
        pending_rows = [row for row in rows if row['state'] == 'pending']
        listed = [row for row in rows if row['state'] != 'pending']
        if pending_rows:
            st.markdown(f'<div class="reg-step-title"><span>1</span>Identifica a quién corresponde cada nombre · {len(pending_rows)}</div>', unsafe_allow_html=True)
            st.caption('Estos nombres no coinciden exactamente con un alumno. Elige al alumno en la lista; si es alguien nuevo, elige «Crear alumno nuevo».')
            for row in pending_rows:
                _render_pending_row(row, by_id)
        elif not unresolved:
            st.success('Todos los nombres están identificados. Revisa la lista de cada clase y confirma.')
        if listed:
            st.markdown(f'<div class="reg-step-title"><span>{2 if pending_rows else 1}</span>Revisa la lista de cada clase</div>', unsafe_allow_html=True)
            st.caption('«Nueva» se guardará al confirmar. «Ya inscrito» no se duplica. Usa «Cambiar» para corregir el alumno, el bloque o la fecha.')
            groups = {}
            for row in listed:
                sid = row['session']['id'] if row['session'] else None
                groups.setdefault((str(row['day']), row['activity_name'], row['block_label'], sid), []).append(row)
            new_by_session = Counter(row['session_id'] for row in all_rows)
            for index, ((_, activity_name, block_label, sid), items) in enumerate(sorted(groups.items(), key=lambda g: g[0][:3])):
                used = len(session_counts.get(sid, set())) + new_by_session.get(sid, 0)
                capacity = capacities.get(sid)
                news = sum(1 for row in items if row['state'] == 'ready')
                with st.container(key=f'registration_class_{index}'):
                    st.markdown(
                        f'<div class="reg-class-head"><div><b>{escape(activity_name)} · {escape(block_label)}</b>'
                        f'<span>{escape(fecha_corta(items[0]["day"]))}</span></div>'
                        f'<div class="reg-class-count">{used}/{capacity if capacity is not None else "—"} cupos ocupados · {news} nueva{"s" if news != 1 else ""}</div></div>',
                        unsafe_allow_html=True)
                    for position, row in enumerate(items, 1):
                        _render_listed_row(row, by_id, position)
        additions = Counter(row['session_id'] for row in all_rows)
        for sid, count in additions.items():
            used = len(session_counts.get(sid, set()))
            if used + count > capacities[sid]:
                unresolved.append('Una clase supera sus cupos disponibles.')
                st.error(f'Una de las clases tiene {capacities[sid]} cupos: {used} inscritos y {count} por agregar. Omite nombres para continuar.')
        if counts['cancelled']:
            st.caption(f"{counts['cancelled']} inscripción(es) canceladas se mantienen canceladas.")
        if unresolved:
            st.warning(' '.join(dict.fromkeys(unresolved)))
    if activities is None:
        migration_notice()
    pending_class = 'reg-review-pending' if pending_people else 'reg-review-ready'
    already = counts['already'] + counts['repeated']
    active_rows = [row for row in rows if row.get('plan') and row['state'] not in ('omitted', 'cancelled')]
    expired = len({row['selected'] for row in active_rows if row['plan']['kind'] in ('expired', 'none')})
    empty = len({row['selected'] for row in active_rows if row['plan']['kind'] == 'empty'})
    summary.markdown(f'<div class="reg-summary"><div><strong>{len(all_rows)}</strong><span>nuevas para guardar</span></div>'
                     f'<div class="{pending_class}"><strong>{pending_people}</strong><span>por identificar</span></div>'
                     f'<div><strong>{already}</strong><span>ya estaban inscritas</span></div>'
                     + (f'<div class="reg-review-pending"><strong>{expired}</strong><span>con plan vencido o sin plan</span></div>' if expired else '')
                     + (f'<div class="reg-review-pending"><strong>{empty}</strong><span>sin clases disponibles</span></div>' if empty else '')
                     + (f'<div><strong>{len(conflicts)}</strong><span>en más de un bloque</span></div>' if conflicts else '') + '</div>',
                     unsafe_allow_html=True)
    if discarded:
        with st.expander('Ver encabezados y líneas descartadas'):
            st.text('\n'.join(discarded))
    with actions:
        detail, button = st.columns([1.2, 1], vertical_alignment='center')
        count_label = '1 inscripción nueva' if len(all_rows) == 1 else f'{len(all_rows)} inscripciones nuevas'
        detail.markdown(f'<div class="reg-action-count">{count_label}</div><div class="reg-muted">' + ('Revisa las advertencias antes de confirmar' if unresolved or conflicts else 'Revisa los nombres y guarda la lista') + '</div>', unsafe_allow_html=True)
        confirmed = button.button('Confirmar inscripciones', type='primary', icon=':material/check_circle:', width='stretch', disabled=bool(unresolved) or not all_rows or activities is None)
    if confirmed:
        try:
            result = sb.rpc('import_registration_lists', {'p_text': source, 'p_entries': all_rows}).execute().data
        except Exception as exc:
            if 'cupos' in str(getattr(exc, 'message', '')).lower():
                st.error('La disponibilidad cambió. Revisa los cupos y vuelve a confirmar. No se guardaron inscripciones parciales.')
            else:
                st.error('No se pudo guardar la lista. No se guardaron inscripciones parciales. Revisa que las clases y los alumnos sigan disponibles.')
        else:
            st.session_state['_registration_flash'] = f"Se guardaron {result['inserted']} inscripción(es). {result['skipped']} ya estaban registradas. Puedes revisar la lista en «Inscritos»."
            st.rerun()
