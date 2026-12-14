"""Listados de pagos: cada sección y sus acciones se actualizan de forma local."""
from datetime import date
from html import escape

import streamlit as st

from lib.auth import db
from lib.payments import load_period, party, concept, matches, movement_date, local_time, annual_summary, all_rows, plan_state
from lib.payment_dialogs import payment_actions, plan_actions
from lib.utils import clp, MESES, today_cl

LABELS = {'paid': 'Pagado', 'pending': 'Pendiente', 'void': 'Anulado'}
PAGE_SIZE = 10


def origin(payment):
    return 'Servicios' if payment.get('service_participant_id') else 'Planes' if payment.get('student_plan_id') else 'Otros pagos'


def _step_page(key, delta):
    st.session_state[key] = max(0, st.session_state.get(key, 0) + delta)


def page_slice(rows, key, signature):
    if st.session_state.get(key + '_filters') != signature:
        st.session_state[key] = 0
        st.session_state[key + '_filters'] = signature
    total_pages = max(1, (len(rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(st.session_state.get(key, 0), total_pages - 1)
    st.session_state[key] = page
    return rows[page * PAGE_SIZE:(page + 1) * PAGE_SIZE], page, total_pages


def page_controls(key, page, pages):
    if pages <= 1:
        return
    previous, label, following = st.columns([1, 2, 1], vertical_alignment='center')
    previous.button('Anterior', key=key + '_previous', on_click=_step_page, args=(key, -1), disabled=page == 0, width='stretch')
    label.caption(f'Página {page + 1} de {pages}')
    following.button('Siguiente', key=key + '_next', on_click=_step_page, args=(key, 1), disabled=page + 1 == pages, width='stretch')


def payment_row(payment, today):
    person = party(payment)
    day = movement_date(payment)
    metadata = day.strftime('%d/%m/%Y') if day else 'Sin fecha'
    if payment['status'] == 'pending':
        created = local_time(payment.get('created_at'))
        age = max(0, (today - created.date()).days) if created else 0
        metadata = f'Creado el {metadata}' + (f' · Hace {age} día(s)' if age else ' · Hoy')
    with st.container(border=True, key='payment_row_' + payment['id']):
        info, amount, actions = st.columns([3, 1.2, 1.8], gap='medium', vertical_alignment='center')
        info.markdown(f'<div class="pay-person">{escape(person["name"])}</div><div class="pay-concept">{escape(concept(payment))}</div><div class="pay-meta">{escape(metadata)} · {origin(payment)}</div>', unsafe_allow_html=True)
        amount.markdown(f'<div class="pay-value {payment["status"]}">{clp(payment["amount"])}</div><span class="pay-status {payment["status"]}">{LABELS[payment["status"]]}</span>', unsafe_allow_html=True)
        with actions.container(key='payment_buttons_' + payment['id']):
            payment_actions(payment)


@st.fragment
def pending_section(pending, today):
    search, source = st.columns([3, 1])
    query = search.text_input('Buscar en los pendientes', placeholder='Nombre, apodo o concepto', key='payments_pending_search', icon=':material/search:')
    selected_origin = source.selectbox('Tipo de cobro', ['Todos', 'Planes', 'Servicios', 'Otros pagos'], key='payments_pending_origin')
    rows = [payment for payment in pending if matches(payment, query) and (selected_origin == 'Todos' or origin(payment) == selected_origin)]
    st.caption('Incluye cobros pendientes de cualquier fecha, ordenados del más antiguo al más reciente.')
    st.markdown(f'<div class="pay-result"><b>{len(rows)} cobro(s)</b> · {clp(sum(p["amount"] for p in rows))} por cobrar</div>', unsafe_allow_html=True)
    shown, page, pages = page_slice(rows, 'payments_pending_page', (query, selected_origin))
    if not rows:
        if pending:
            st.info('No hay pendientes con esos filtros.')
        else:
            st.success('No hay cobros pendientes. Todo al día.')
    for payment in shown:
        payment_row(payment, today)
    page_controls('payments_pending_page', page, pages)


@st.fragment
def history_section(today):
    a, b, c = st.columns([1, 1.6, 2.4])
    year = int(a.number_input('Año', min_value=1900, max_value=2100, value=today.year, step=1, key='payments_history_year'))
    month = b.selectbox('Mes', [None] + list(range(1, 13)), index=today.month,
                        format_func=lambda value: 'Todo el año' if value is None else MESES[value - 1].capitalize(), key='payments_history_month')
    query = c.text_input('Buscar movimientos', placeholder='Nombre, apodo o concepto', key='payments_history_search', icon=':material/search:')
    status = st.pills('Estado', ['Todos', 'Pagados', 'Pendientes', 'Anulados'], default='Todos', key='payments_history_status') or 'Todos'
    state = {'Pagados': 'paid', 'Pendientes': 'pending', 'Anulados': 'void'}.get(status)
    payments = load_period(db(), year, month, state)
    rows = [payment for payment in payments if matches(payment, query)]
    st.caption('El período usa la fecha del pago; los cobros pendientes usan su fecha de registro.')
    paid = sum(p['amount'] for p in rows if p['status'] == 'paid')
    pending = sum(p['amount'] for p in rows if p['status'] == 'pending')
    st.markdown(f'<div class="pay-result"><b>{len(rows)} movimiento(s)</b> · Pagado: {clp(paid)} · Pendiente: {clp(pending)}</div>', unsafe_allow_html=True)
    shown, page, pages = page_slice(rows, 'payments_history_page', (year, month, query, status))
    if not shown:
        st.info('No hay movimientos para ese período y filtros.')
    for payment in shown:
        payment_row(payment, today)
    page_controls('payments_history_page', page, pages)


def annual_table(rows, year):
    headers = ''.join(f'<th>{month[:3].capitalize()}</th>' for month in MESES)
    body = []
    for person in rows:
        cells = []
        for month in range(1, 13):
            value = person['months'].get(month, {})
            paid, pending = value.get('paid_count', 0), value.get('pending_count', 0)
            if paid and pending:
                label, tone = 'Pago + pend.', 'mixed'
            elif paid:
                label, tone = '✓ Pago', 'paid'
            elif pending:
                label, tone = 'Pendiente', 'pending'
            else:
                label, tone = '—', 'empty'
            title = f"Pagado: {clp(value.get('paid', 0))} · Pendiente: {clp(value.get('pending', 0))}"
            cells.append(f'<td title="{title}"><span class="pay-cell {tone}">{label}</span></td>')
        body.append(f'<tr><td>{escape(person["name"])}</td>{"".join(cells)}<td>{clp(person["paid"])}</td><td>{clp(person["pending"])}</td></tr>')
    return f'<div class="pay-annual-wrap" tabindex="0" aria-label="Resumen de pagos por mes, con desplazamiento horizontal"><table class="pay-annual"><thead><tr><th>Persona</th>{headers}<th>Pagado {year}</th><th>Pendiente {year}</th></tr></thead><tbody>{"".join(body)}</tbody></table></div>'


@st.fragment
def annual_section(today):
    a, b = st.columns([1, 3])
    year = int(a.number_input('Año', min_value=1900, max_value=2100, value=today.year, step=1, key='payments_annual_year'))
    query = b.text_input('Buscar persona', placeholder='Nombre o apodo', key='payments_annual_search', icon=':material/search:')
    rows = annual_summary(load_period(db(), year), year)
    from lib.payments import normalized
    text = normalized(query).strip()
    rows = [row for row in rows if text in normalized(row['name'] + ' ' + row['nickname'])]
    st.markdown('<div class="pay-legend"><span class="pay-cell paid">✓ Hubo pagos</span><span class="pay-cell pending">Hay pendientes</span><span class="pay-cell mixed">Pago + pendiente</span><span>— Sin movimientos</span></div>', unsafe_allow_html=True)
    st.caption('Consulta los importes y los registros individuales en Historial. Desliza la tabla para ver todos los meses.')
    shown, page, pages = page_slice(rows, 'payments_annual_page', (year, query))
    if shown:
        st.markdown(annual_table(shown, year), unsafe_allow_html=True)
    else:
        st.info('No hay movimientos registrados en ese año con esos filtros.')
    page_controls('payments_annual_page', page, pages)


@st.fragment
def plans_section(today):
    query = st.text_input('Buscar plan o alumno', placeholder='Nombre, apodo o plan', key='payments_plan_search', icon=':material/search:')
    status = st.pills('Mostrar planes', ['Vigentes', 'Por vencer', 'Programados', 'Agotados', 'Vencidos', 'Todos'], default='Vigentes', key='payments_plan_status') or 'Vigentes'
    plans = all_rows(lambda first, last: db().table('student_plans').select('id,student_id,plan_name,open_box_total,open_box_used,personal_total,personal_used,starts_on,expires_on,status,students(full_name,nickname)')
        .in_('status', ['active', 'exhausted']).order('expires_on').order('id').range(first, last))
    from datetime import timedelta
    from lib.payments import normalized
    rows = []
    for plan in plans:
        state = plan_state(plan, today)
        if status == 'Vigentes' and state != 'Vigente':
            continue
        if status == 'Por vencer' and not (state == 'Vigente' and today <= date.fromisoformat(str(plan['expires_on'])) <= today + timedelta(days=7)):
            continue
        if status in ('Programados', 'Agotados', 'Vencidos') and state != {'Programados': 'Programado', 'Agotados': 'Agotado', 'Vencidos': 'Vencido'}[status]:
            continue
        person = plan.get('students') or {}
        text = normalized(person.get('full_name', '') + ' ' + person.get('nickname', '') + ' ' + plan['plan_name'])
        if not all(word in text for word in normalized(query).split()):
            continue
        rows.append((plan, state))
    st.caption(f'{len(rows)} plan(es). Los cobros pendientes se gestionan en Por cobrar.')
    shown, page, pages = page_slice(rows, 'payments_plan_page', (query, status))
    if not shown:
        st.info('No hay planes con esos filtros.')
    for plan, state in shown:
        person = plan.get('students') or {}
        total = plan['open_box_total']
        remaining = 'OpenBox ilimitado' if total is None else f"{max(0, total - plan['open_box_used'])} OpenBox disponibles"
        if plan['personal_total']:
            remaining += f" · {max(0, plan['personal_total'] - plan['personal_used'])} personalizadas disponibles"
        with st.container(border=True, key='payment_row_plan_' + plan['id']):
            left, right = st.columns([3, 1.5], vertical_alignment='center')
            left.markdown(f'<div class="pay-person">{escape(person.get("full_name", "Alumno"))}</div><div class="pay-concept">{escape(plan["plan_name"])}</div><div class="pay-meta">{escape(remaining)} · Vence el {date.fromisoformat(str(plan["expires_on"])):%d/%m/%Y} · {state}</div>', unsafe_allow_html=True)
            with right:
                plan_actions(plan, today)
    page_controls('payments_plan_page', page, pages)
