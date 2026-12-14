"""Planilla de cobros de un servicio extra: grilla mensual (como OpenBox) o lista de clases."""
from datetime import datetime
from html import escape
from uuid import uuid4

import streamlit as st

from lib.auth import db
from lib.payments import all_rows
from lib.payment_dialogs import show_error, payment_fields
from lib.service_billing import MODES, monthly_rows, per_class_rows, per_class_grid, batch_entry, price_for
from lib.utils import clp, MESES, TZ



def load_service_data(sb, service, year):
    start = datetime(year, 1, 1, tzinfo=TZ).isoformat()
    end = datetime(year + 1, 1, 1, tzinfo=TZ).isoformat()
    enrollments = all_rows(lambda a, b: sb.table('activity_enrollments')
        .select('id,session_id,student_id,external_name,status,students(full_name,nickname),activity_sessions!inner(starts_at,status,activity_id)')
        .eq('activity_sessions.activity_id', service['activity_id'])
        .gte('activity_sessions.starts_at', start).lt('activity_sessions.starts_at', end)
        .order('id').range(a, b))
    for enrollment in enrollments:
        # Una clase cancelada no cuenta como uso del servicio.
        if (enrollment.get('activity_sessions') or {}).get('status') == 'cancelled':
            enrollment['status'] = 'cancelled'
    participants = all_rows(lambda a, b: sb.table('service_participants')
        .select('id,student_id,external_name,students(full_name,nickname)').eq('service_id', service['id'])
        .order('id').range(a, b))
    ids = [p['id'] for p in participants]
    payments = []
    for offset in range(0, len(ids), 150):
        chunk = ids[offset:offset + 150]
        payments += all_rows(lambda a, b: sb.table('payments')
            .select('id,service_participant_id,activity_enrollment_id,status,amount,billing_month,paid_at,created_at')
            .in_('service_participant_id', chunk).in_('status', ['paid', 'pending']).order('id').range(a, b))
    return enrollments, participants, payments


def _bump():
    st.session_state['sheet_revision'] = st.session_state.get('sheet_revision', 0) + 1


@st.dialog('Revisar pagos del servicio', width='large')
def service_checkout(service, cells, request_id):
    st.caption(f"{service['name']} · cobro {MODES[service['billing_mode']].lower()}. Revisa los montos antes de confirmar.")
    with st.container(border=True):
        st.markdown('**Datos del pago**')
        method, paid_on = payment_fields('service_common_' + request_id)
        if len(cells) > 1:
            st.caption('La forma de pago y la fecha se aplican a todos los cobros seleccionados.')
    total, amounts = 0, {}
    for cell in cells:
        with st.container(border=True):
            if service['billing_mode'] == 'per_class':
                when = cell['when']
            else:
                when = f"{MESES[int(cell['month'][5:]) - 1].capitalize()} {cell['month'][:4]}"
                if cell.get('note'):
                    when += ' · ' + cell['note']
            left, right = st.columns([2, 1], vertical_alignment='center')
            left.markdown(f"**{escape(cell['name'])}**  \n{escape(when)}" + ('  \n_Pendiente existente_' if cell['payment_ids'] else ''))
            amounts[cell['key']] = int(right.number_input('Monto en pesos', min_value=0, value=int(cell['amount']), step=1000,
                                                          key='service_amount_' + request_id + cell['key']))
            total += amounts[cell['key']]
    st.markdown(f"### Total: {clp(total)}")
    if st.button(f'Confirmar {len(cells)} pago(s)', type='primary', width='stretch'):
        if not method:
            st.error('Selecciona la forma de pago antes de confirmar.')
            return
        entries = [batch_entry(cell, service, amounts[cell['key']], method, paid_on) for cell in cells]
        try:
            db().rpc('register_service_payment_batch', dict(p_request_id=request_id, p_entries=entries)).execute()
        except Exception as exc:
            show_error(exc)
            return
        st.session_state['_flash_pago'] = f"{len(entries)} pago(s) de {service['name']} registrados · {clp(total)}."
        _bump()
        st.rerun()


def _monthly(service, data, year, today):
    from lib.payment_sheet import sheet_component, month_details
    enrollments, participants, payments = data
    rows = monthly_rows(service, enrollments, participants, payments, year)
    st.caption(f"Cobro mensual · alumnos {clp(price_for(service, True))} · externos {clp(price_for(service, False))}. "
               'Aparecen las personas inscritas este año. Marca los meses y confirma varios pagos juntos.')
    if not rows:
        st.info(f"Todavía no hay personas inscritas en {service['name']} este año. Inscríbelas desde Inscripciones WhatsApp → Pegar listas.")
        return
    result = sheet_component(key=f"service_sheet_{service['id']}_{year}_{st.session_state.get('sheet_revision', 0)}",
        data=dict(rows=rows, year=year, month=today.month if year == today.year else 1, person_label='Persona / valor mensual',
                  search_label='Buscar persona', people_label='personas',
                  legend=[['paid', '✓ Pagado'], ['pending', 'Pendiente'], ['new', '□ Sin cobro']]),
        on_checkout_change=lambda: None, on_edit_change=lambda: None, on_details_change=lambda: None)
    cells = {c['key']: c for row in rows for c in row['cells']}
    if result.checkout:
        selected = [cells[k] for k in dict.fromkeys(result.checkout) if k in cells and cells[k]['selectable']]
        if selected and len(selected) <= 100:
            service_checkout(service, selected, str(uuid4()))
    if result.details and result.details in cells:
        month_details(cells[result.details])


def _per_class(service, data, year, today):
    from lib.payment_sheet import sheet_component, month_details
    enrollments, _, payments = data
    month_col, _ = st.columns([1, 4])
    month = month_col.selectbox('Mes', range(1, 13), index=(today.month if year == today.year else 1) - 1,
                         format_func=lambda m: f'{MESES[m - 1].capitalize()} {year}', key=f"service_month_{service['id']}")
    rows = per_class_rows(service, enrollments, payments, f'{year}-{month:02d}')
    st.caption(f"Cobro por clase · alumnos {clp(price_for(service, True))} · externos {clp(price_for(service, False))}. "
               'Cada columna es una clase del mes. Marca las clases que te pagaron y confirma varios pagos juntos.')
    if not rows:
        st.info(f"No hay inscritos en {service['name']} este mes. Inscríbelos desde Inscripciones WhatsApp → Pegar listas.")
        return
    columns, grid, start = per_class_grid(service, rows, today)
    key = f"{service['id']}_{year}_{month}"
    result = sheet_component(key=f"service_class_sheet_{key}_{st.session_state.get('sheet_revision', 0)}",
        data=dict(rows=grid, year=year, month=start + 1, columns=columns, columns_key=key,
                  person_label='Persona / valor por clase', search_label='Buscar persona', people_label='personas',
                  empty_label='No hay personas con esta búsqueda.',
                  legend=[['paid', '✓ Pagado'], ['pending', 'Pendiente'], ['new', '□ Sin cobro'], ['none', '— No inscrito']]),
        on_checkout_change=lambda: None, on_edit_change=lambda: None, on_details_change=lambda: None)
    cells = {c['key']: c for row in grid for c in row['cells'] if c['state'] != 'none'}
    if result.checkout:
        selected = [cells[k] for k in dict.fromkeys(result.checkout) if k in cells and cells[k]['selectable']]
        if selected and len(selected) <= 100:
            service_checkout(service, selected, str(uuid4()))
    if result.details and result.details in cells:
        month_details(cells[result.details])


def service_sheet(service, year, today, data=None):
    """data: datos del año en curso ya cargados por Pagos, para no consultarlos dos veces."""
    try:
        if data is None or year != today.year:
            data = load_service_data(db(), service, year)
    except Exception as exc:
        show_error(exc)
        return
    if service['billing_mode'] == 'per_class':
        _per_class(service, data, year, today)
    else:
        _monthly(service, data, year, today)
