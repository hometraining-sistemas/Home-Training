"""Diálogos de cobro, asignación y corrección de pagos manuales."""
from uuid import uuid4

import streamlit as st

from lib.auth import db
from lib.edad import campo_nacimiento, guardar_nacimiento
from lib.planes import METODOS, METODO_TXT, planes_activos
from lib.payments import load_pending, load_payment, party, concept, create_plan_payment, settle, annul, movement_date
from lib.utils import clp, today_cl


def show_error(exc):
    code = getattr(exc, 'code', '')
    if code == 'PGRST202':
        st.error('Falta aplicar la actualización de pagos en Supabase antes de guardar.')
        st.caption('Actualización: 20261112c_pagos_atomicos.sql y 20261112d_planilla_pagos.sql')
    elif code == 'P0001':
        st.error(getattr(exc, 'message', 'No se pudo completar la operación.'))
    else:
        st.error('No pudimos confirmar el guardado. Revisa la conexión y vuelve a intentarlo desde esta ventana.')


def payment_fields(key):
    method_col, date_col = st.columns(2)
    method = method_col.selectbox('Forma de pago', METODOS, index=None, format_func=METODO_TXT.get,
                                 placeholder='Selecciona cómo pagó', key=key + '_method')
    paid_on = date_col.date_input('Fecha del pago', value=today_cl(), max_value=today_cl(), key=key + '_paid_on')
    return method, paid_on


def _settle_form(payment, key):
    st.markdown(f"**{party(payment)['name']}**")
    st.caption(concept(payment))
    st.markdown(f"### {clp(payment['amount'])}")
    with st.form(key + '_form'):
        method, paid_on = payment_fields(key)
        if st.form_submit_button('Confirmar pago', type='primary', width='stretch'):
            if method is None:
                st.error('Selecciona la forma de pago.')
                return
            try:
                result = settle(db(), payment, method, paid_on)
            except Exception as exc:
                show_error(exc)
                return
            st.session_state['_flash_pago'] = 'Este pago ya estaba registrado.' if result.get('already_paid') else f"Pago de {party(payment)['name']} registrado: {clp(payment['amount'])}."
            st.rerun()


@st.dialog('Cobrar pendiente', width='medium')
def collect_dialog(payment_id):
    payment = load_payment(db(), payment_id)
    if not payment:
        st.info('Este pago ya no está disponible.')
    elif payment['status'] != 'pending':
        st.info('Este pago ya fue cobrado o anulado. Actualiza el listado.')
    else:
        _settle_form(payment, 'collect_' + payment_id)


@st.dialog('Registrar pago', width='large')
def register_dialog(request_id, student_id=None, force_new=False):
    sb = db()
    students = sb.table('students').select('id,full_name,nickname').eq('active', True).order('full_name').execute().data
    if not students:
        st.info('Primero crea un alumno en Alumnos.')
        return
    selected_index = next((i for i, student in enumerate(students) if student['id'] == student_id), None)
    student = st.selectbox('Alumno', students, index=selected_index,
        format_func=lambda item: item['full_name'] + (f" · {item['nickname']}" if item['nickname'] != item['full_name'] else ''),
        placeholder='Busca por nombre o apodo', key='register_student_' + request_id)
    if not student:
        st.caption('Selecciona a quién corresponde el pago para continuar.')
        return
    pending = load_pending(sb, student['id'])
    mode = 'Nuevo plan y pago'
    if pending and not force_new:
        mode = st.segmented_control('Qué deseas registrar', ['Cobrar un pendiente', 'Nuevo plan y pago'],
            default='Cobrar un pendiente', key=f'register_mode_{request_id}_{student["id"]}') or 'Cobrar un pendiente'
    if mode == 'Cobrar un pendiente':
        payment = st.selectbox('Cobro pendiente', pending,
            format_func=lambda p: f"{concept(p)} · {clp(p['amount'])}", key='register_pending_' + request_id)
        st.caption('Se registrará el pago del cobro existente. Su plan conserva las sesiones y la vigencia.')
        _settle_form(payment, 'register_existing_' + request_id)
        return
    plans = planes_activos(sb)
    if not plans:
        st.info('No hay planes activos para asignar.')
        return
    categories = [category for category in ('open_box', 'personal') if any(p['category'] == category for p in plans)]
    category = st.selectbox('Tipo de plan', categories, format_func=lambda value: 'OpenBox' if value == 'open_box' else 'Personalizados', key='register_category_' + request_id)
    options = [plan for plan in plans if plan['category'] == category]
    plan = st.selectbox('Plan', options, format_func=lambda p: f"{p['name']} · {clp(p['price'])}", key=f'register_plan_{request_id}_{category}')
    if plan.get('notes'):
        st.caption(plan['notes'])
    nacimiento = campo_nacimiento(sb, plan, student['id'], today_cl(), 'register_' + request_id)
    status = st.segmented_control('Estado del pago', ['Pagado', 'Pendiente'], default='Pagado', key='register_status_' + request_id) or 'Pagado'
    with st.form('register_plan_form_' + request_id):
        a, b = st.columns(2)
        starts_on = a.date_input('Inicio del plan', value=today_cl(), key='register_start_' + request_id)
        days = b.number_input('Vigencia en días', min_value=1, value=int(plan['validity_days']), key=f'register_days_{request_id}_{plan["id"]}')
        amount = st.number_input('Monto en pesos', min_value=0, value=int(plan['price']), step=1000,
            help='Puedes ajustar el monto si corresponde un descuento.', key=f'register_amount_{request_id}_{plan["id"]}')
        method, paid_on = (None, None)
        if status == 'Pagado':
            method, paid_on = payment_fields('register_new_' + request_id)
        else:
            st.caption('El cobro quedará en Por cobrar hasta que registres el pago.')
        st.caption('Se creará un plan nuevo para este alumno junto con su pago o cobro pendiente.')
        if st.form_submit_button('Guardar plan y pago', type='primary', width='stretch'):
            if status == 'Pagado' and method is None:
                st.error('Selecciona la forma de pago.')
                return
            try:
                result = create_plan_payment(sb, student['id'], plan['id'], starts_on, days, amount,
                    'paid' if status == 'Pagado' else 'pending', method, paid_on, request_id)
            except Exception as exc:
                show_error(exc)
                return
            age_note = guardar_nacimiento(sb, student['id'], nacimiento) if nacimiento else ''
            actual_status = 'pagado' if result['payment']['status'] == 'paid' else 'pendiente de pago'
            st.session_state['_flash_pago'] = f"Plan «{plan['name']}» asignado a {student['full_name']}: {actual_status}.{age_note}"
            st.rerun()


@st.dialog('Anular pago', width='medium')
def void_dialog(payment_id):
    payment = load_payment(db(), payment_id)
    if not payment or payment['status'] == 'void':
        st.info('Este pago ya no está disponible para anular.')
        return
    st.markdown(f"**{party(payment)['name']}** · {clp(payment['amount'])}")
    st.caption(concept(payment))
    st.caption('El pago queda como anulado y conserva su respaldo. El plan del alumno mantiene sus sesiones.')
    with st.form('void_payment_' + payment_id):
        reason = st.text_area('Motivo de la anulación', height=100, max_chars=1000, placeholder='Describe por qué se corrige este registro.')
        if st.form_submit_button('Confirmar anulación', type='primary', width='stretch'):
            if not reason.strip():
                st.error('Indica el motivo de la anulación.')
                return
            try:
                annul(db(), payment, reason)
            except Exception as exc:
                show_error(exc)
                return
            st.session_state['_flash_pago'] = 'Pago anulado con su motivo. El plan se mantiene.'
            st.rerun()


@st.dialog('Detalle del pago', width='medium')
def detail_dialog(payment_id):
    payment = load_payment(db(), payment_id)
    if not payment:
        st.info('Este pago ya no está disponible.')
        return
    st.markdown(f"### {party(payment)['name']}")
    st.caption(concept(payment))
    st.markdown(f"## {clp(payment['amount'])}")
    labels = {'paid': 'Pagado', 'pending': 'Pendiente', 'void': 'Anulado'}
    left, right = st.columns(2)
    left.write('**Estado**')
    left.write(labels[payment['status']])
    right.write('**Forma de pago**')
    right.write(METODO_TXT.get(payment.get('method'), 'Por registrar'))
    day = movement_date(payment)
    st.write('**Fecha registrada:** ' + (day.strftime('%d/%m/%Y') if day else 'Sin fecha'))
    if payment.get('void_reason'):
        st.write('**Motivo de anulación:** ' + payment['void_reason'])
    plan = payment.get('student_plans') or {}
    if plan.get('starts_on') and plan.get('expires_on'):
        st.caption(f"Plan desde {plan['starts_on']} hasta {plan['expires_on']}")


@st.dialog('Agregar clases personalizadas', width='medium')
def personal_classes_dialog(plan_id):
    result = db().table('student_plans').select('id,plan_name,personal_total,personal_used,starts_on,expires_on,status,students(full_name)').eq('id', plan_id).maybe_single().execute()
    plan = result.data if result else None
    if not plan:
        st.info('Este plan ya no está disponible.')
        return
    st.markdown(f"**{(plan['students'] or {}).get('full_name', 'Alumno')}** · {plan['plan_name']}")
    st.caption(f"Usadas: {plan['personal_used']} de {plan['personal_total']} personalizadas. El cobro de las clases adicionales se registra por separado.")
    with st.form('add_personal_' + plan_id):
        count = st.number_input('Clases a agregar', min_value=1, value=4)
        if st.form_submit_button('Agregar clases al plan', type='primary', width='stretch'):
            try:
                db().rpc('add_personal_classes', dict(p_student_plan_id=plan_id, p_count=int(count), p_expected_total=plan['personal_total'])).execute()
            except Exception as exc:
                show_error(exc)
                return
            st.session_state['_flash_pago'] = f'{count} clases personalizadas agregadas al plan.'
            st.rerun()


@st.fragment
def register_button():
    if st.button('Registrar pago', type='primary', icon=':material/add:', width='stretch', key='btn_reg_pago'):
        register_dialog(str(uuid4()))


@st.fragment
def payment_actions(payment):
    if payment['status'] == 'void':
        if st.button('Ver detalle', key='detail_' + payment['id'], width='stretch'):
            detail_dialog(payment['id'])
        return
    if payment['status'] == 'pending':
        collect, more = st.columns([1, 1], gap='small')
        if collect.button('Cobrar', type='primary', width='stretch', key='collect_' + payment['id']):
            collect_dialog(payment['id'])
    else:
        more = st.container()
    with more.container(key='payment_actions_' + payment['id']):
        with st.popover('Acciones', icon=':material/more_horiz:', use_container_width=True):
            if st.button('Ver detalle', width='stretch', key='detail_' + payment['id']):
                detail_dialog(payment['id'])
            if payment['status'] != 'void' and st.button('Anular pago', width='stretch', key='void_' + payment['id']):
                void_dialog(payment['id'])


@st.fragment
def plan_actions(plan, today):
    with st.popover('Acciones del plan', icon=':material/more_horiz:', use_container_width=True):
        if st.button('Ver alumno', key='plan_student_' + plan['id'], width='stretch'):
            st.session_state['alumno_ficha'] = plan['student_id']
            st.switch_page('views/alumnos.py')
        if st.button('Asignar o renovar plan', key='plan_renew_' + plan['id'], width='stretch'):
            register_dialog(str(uuid4()), plan['student_id'], force_new=True)
        if plan['status'] == 'active' and str(plan['starts_on']) <= str(today) <= str(plan['expires_on']):
            if st.button('Agregar personalizadas', key='plan_extra_' + plan['id'], width='stretch'):
                personal_classes_dialog(plan['id'])
