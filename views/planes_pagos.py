"""Cobros pendientes, historial, resumen anual y planes del gimnasio, por OpenBox o por servicio extra."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from html import escape

import streamlit as st

from lib.auth import db, is_admin
from lib.ui import page_header
from lib.utils import today_cl, clp, MESES, TZ
from lib.payments import load_period, load_pending, party
from lib.payment_dialogs import register_button
from lib.payment_style import inject_payment_css
from lib.payment_sheet import sheet_section
from lib.payment_ui import pending_section, history_section, annual_section, plans_section
from lib.service_billing import load_services, service_summary, MODES
from lib.service_sheet import load_service_data

if not is_admin():
    st.error('Esta sección está disponible para el administrador.')
    st.stop()

sb = db()
today = today_cl()
now = datetime.now(TZ)
inject_payment_css()
heading, action = st.columns([4, 1.6], vertical_alignment='center')
with heading:
    page_header('Pagos', 'Registra cobros, revisa pendientes y consulta los movimientos del gimnasio')
with action:
    register_button()
if '_flash_pago' in st.session_state:
    st.success(st.session_state.pop('_flash_pago'))

try:
    services = load_services(sb)
except Exception:
    services = []  # Sin la migración de servicios, Pagos sigue funcionando solo con OpenBox.

expiry_query = sb.table('student_plans').select('id', count='exact').eq('status', 'active') \
    .lte('starts_on', str(today)).gte('expires_on', str(today)).lte('expires_on', str(today + timedelta(days=7))).limit(1)
# Los workers hacen consultas HTTP; todos los elementos visuales se dibujan en el hilo principal.
with ThreadPoolExecutor(max_workers=4) as pool:
    paid_future = pool.submit(load_period, sb, today.year, today.month, 'paid')
    pending_future = pool.submit(load_pending, sb)
    expiry_future = pool.submit(expiry_query.execute)
    service_futures = {s['id']: pool.submit(load_service_data, sb, s, today.year) for s in services}
    service_data = {}
    paid = paid_future.result()
    pending = pending_future.result()
    expiring = expiry_future.result().count or 0
    summaries = {}
    for service in services:
        try:
            service_data[service['id']] = service_futures[service['id']].result()
            summaries[service['id']] = service_summary(service, *service_data[service['id']], now)
        except Exception:
            summaries[service['id']] = None

by_id = {s['id']: s for s in services}


def service_of(payment):
    return (payment.get('service_participants') or {}).get('service_id')


def is_openbox(payment):
    return not payment.get('service_participant_id')


def kpi_cards(items):
    """items: (etiqueta, valor, nota, color) con color en paid, owed, people, info."""
    cards = ''.join(f'<div class="pay-kpi {c}"><div class="l">{escape(l)}</div><div class="v">{escape(str(v))}</div>'
                    f'<div class="n">{escape(n)}</div></div>' for l, v, n, c in items)
    st.markdown(f'<div class="pay-kpis">{cards}</div>', unsafe_allow_html=True)


def choose(scope):
    st.session_state['payments_scope'] = scope


month_label = f'{MESES[today.month - 1].capitalize()} {today.year}'
openbox_paid = sum(p['amount'] for p in paid if is_openbox(p))
openbox_pending = [p for p in pending if is_openbox(p)]
openbox_owed = sum(p['amount'] for p in openbox_pending)
services_owed = sum(s['owed'] for s in summaries.values() if s)

with st.container(key='payments_workspace'):
    labels = {'all': 'Todo', 'open_box': 'OpenBox'} | {s['id']: s['name'] for s in services}
    if st.session_state.get('payments_scope') not in labels:
        st.session_state['payments_scope'] = 'all'
    with st.container(key='payments_scope_bar'):
        scope = st.segmented_control('Ver pagos de', list(labels), format_func=labels.get, key='payments_scope') or 'all'
    service = by_id.get(scope)

    if scope == 'all':
        people = {party(p)['identity'] for p in openbox_pending}
        for summary in summaries.values():
            people |= summary['people'] if summary else set()
        kpi_cards([
            ('Cobrado este mes', clp(sum(p['amount'] for p in paid)), month_label + ' · todo', 'paid'),
            ('Por cobrar', clp(openbox_owed + services_owed), f'OpenBox {clp(openbox_owed)} · servicios {clp(services_owed)}', 'owed'),
            ('Personas con deuda', len(people), 'OpenBox y servicios extra', 'people'),
            ('Planes por vencer', expiring, 'en los próximos 7 días', 'info'),
        ])
    elif scope == 'open_box':
        kpi_cards([
            ('Cobrado este mes', clp(openbox_paid), month_label + ' · OpenBox', 'paid'),
            ('Por cobrar', clp(openbox_owed), f'{len(openbox_pending)} cobro(s) pendientes', 'owed'),
            ('Personas con deuda', len({party(p)['identity'] for p in openbox_pending}), 'con pendientes de planes', 'people'),
            ('Planes por vencer', expiring, 'en los próximos 7 días', 'info'),
        ])
    else:
        summary = summaries.get(scope)
        if summary is None:
            st.warning(f"No se pudieron calcular los indicadores de {service['name']}. La planilla sigue disponible.")
        else:
            unit = 'clase(s)' if service['billing_mode'] == 'per_class' else 'mes(es)'
            kpi_cards([
                ('Cobrado este mes', clp(summary['paid_month']), f"{month_label} · {service['name']}", 'paid'),
                ('Por cobrar', clp(summary['owed']), f"pendientes y {summary['unpaid']} {unit} sin pagar", 'owed'),
                ('Personas con deuda', len(summary['people']), f"en {service['name']}", 'people'),
                ('Cobro', MODES[service['billing_mode']], f"alumnos {clp(service['price'])}", 'info'),
            ])

    sections = ['Planilla', 'Por cobrar', 'Historial', 'Resumen anual'] + (['Planes'] if scope in ('all', 'open_box') else [])
    if st.session_state.get('payments_section') not in sections:
        st.session_state['payments_section'] = 'Planilla'
    section = st.segmented_control('Consulta de pagos', sections, key='payments_section') or 'Planilla'

    if section == 'Planilla':
        if scope == 'all':
            st.markdown('<div class="pay-breakdown-title">Por cobrar por actividad</div>', unsafe_allow_html=True)
            rows = [('open_box', 'OpenBox', openbox_paid, openbox_owed, 'Planes mensuales')]
            rows += [(s['id'], s['name'], (summaries[s['id']] or {}).get('paid_month', 0), (summaries[s['id']] or {}).get('owed', 0),
                      MODES[s['billing_mode']]) for s in services]
            for key, name, got, owed, mode in rows:
                with st.container(key=f'pay_breakdown_{key}', border=True):
                    info, action = st.columns([5, 1.3], vertical_alignment='center')
                    info.markdown(f'<div class="pay-act-row"><div><div class="pay-act">{escape(name)}</div><div class="pay-act-mode">{escape(mode)}</div></div>'
                                  f'<div class="pay-mini paid">Cobrado mes<b>{clp(got)}</b></div>'
                                  f'<div class="pay-mini owed">Por cobrar<b>{clp(owed)}</b></div></div>', unsafe_allow_html=True)
                    action.button('Ver planilla', key=f'open_scope_{key}', on_click=choose, args=(key,), width='stretch', icon=':material/table_view:')
        else:
            sheet_section(today, service, service_data.get(scope))
    elif section == 'Por cobrar':
        shown = pending if scope == 'all' else openbox_pending if scope == 'open_box' else [p for p in pending if service_of(p) == scope]
        if service:
            st.caption(f"Pendientes registrados de {service['name']}. Las clases o meses sin cobro se marcan directamente en la Planilla.")
        pending_section(shown, today)
    elif section == 'Historial':
        history_section(today)
    elif section == 'Resumen anual':
        annual_section(today)
    elif section == 'Planes':
        plans_section(today)
