"""Planilla de cobros: selección local y confirmación transaccional por lote."""
from calendar import monthrange
from datetime import date, timedelta
from html import escape
from pathlib import Path
from uuid import uuid4

import streamlit as st
from streamlit.components.v2 import component

from lib.auth import db
from lib.payments import all_rows, local_time
from lib.planes import planes_activos, METODOS, METODO_TXT
from lib.payment_dialogs import show_error, payment_fields
from lib.utils import clp, MESES

ASSETS = Path(__file__).parent / 'payment_sheet_assets'
sheet_component = component('home_training_payment_sheet', html='<div id="sheet"></div>',
    css=(ASSETS / 'sheet.css').read_text(encoding='utf-8'), js=(ASSETS / 'sheet.js').read_text(encoding='utf-8'))


def billing_month(payment, assignments):
    plan = assignments.get(payment.get('student_plan_id'), payment.get('student_plans') or {})
    value = payment.get('billing_month') or plan.get('starts_on')
    return str(value)[:7] if value else local_time(payment['created_at']).strftime('%Y-%m')


def build_rows(students, preferences, plans, assignments, payments, year):
    prefs = {p['student_id']: p for p in preferences}
    catalog = {p['id']: p for p in plans}
    assignment_map = {p['id']: p for p in assignments}
    rows = []
    for student in students:
        sid = student['id']; pref = prefs.get(sid, {})
        plan = catalog.get(pref.get('plan_id'), {})
        row = dict(id=sid, name=student['full_name'], nickname=student.get('nickname', ''),
                   plan=plan.get('name', 'Configurar plan'), amount=int(pref.get('amount', 0)), cells=[])
        for month in range(1, 13):
            key = f'{year}-{month:02d}'; first = date(year, month, 1); last = date(year, month, monthrange(year, month)[1])
            movements = [p for p in payments if p.get('student_id') == sid and p.get('student_plan_id') and not p.get('service_participant_id') and p['status'] != 'void' and billing_month(p, assignment_map) == key]
            pending = [p for p in movements if p['status'] == 'pending']; paid = [p for p in movements if p['status'] == 'paid']
            contracts = [p for p in assignments if p['student_id'] == sid and p['status'] != 'cancelled']
            covered = any(date.fromisoformat(p['starts_on']) <= first and date.fromisoformat(p['expires_on']) >= last for p in contracts)
            overlapping = [date.fromisoformat(p['expires_on']) for p in contracts if date.fromisoformat(p['starts_on']) <= last and date.fromisoformat(p['expires_on']) >= first]
            starts = max([first] + [expiry + timedelta(days=1) for expiry in overlapping])
            state = 'pending' if pending else 'paid' if paid else 'covered' if covered else 'new'
            selectable = len(pending) == 1 or (state == 'new' and bool(plan) and plan.get('active') and starts <= last)
            value = sum(int(p['amount']) for p in pending) if pending else sum(int(p['amount']) for p in paid) if paid else row['amount']
            row['cells'].append(dict(key=f'{sid}:{key}', month=key, state=state, mixed=bool(paid and pending),
                amount=value, selectable=bool(selectable), payment_ids=[p['id'] for p in pending],
                detail_ids=[p['id'] for p in movements], plan_id=plan.get('id'), starts_on=str(starts), expected_amount=value,
                student_id=sid, name=row['name'], plan=row['plan'], agreed_amount=row['amount'], validity_days=int(plan.get('validity_days',30))))
        rows.append(row)
    return rows


@st.dialog('Plan y valor acordado', width='medium')
def edit_billing(student, preference, catalog):
    st.markdown(f"### {student['full_name']}")
    st.caption('Este acuerdo se usará en próximos cobros. Los planes asignados, sesiones y pagos anteriores se conservan.')
    if not catalog:
        st.info('No hay planes activos disponibles.'); return
    index = next((i for i,p in enumerate(catalog) if p['id'] == preference.get('plan_id')), 0)
    plan = st.selectbox('Plan para próximos cobros', catalog, index=index, format_func=lambda p: f"{p['name']} · {clp(p['price'])}")
    with st.form('edit_billing_form'):
        amount = st.number_input('Valor acordado en pesos', min_value=0, value=int(preference.get('amount',plan['price'])) if plan['id'] == preference.get('plan_id') else int(plan['price']), step=1000, key='agreed_'+plan['id'])
        if st.form_submit_button('Guardar acuerdo', type='primary', width='stretch'):
            try:
                db().rpc('save_student_billing',dict(p_student_id=student['id'],p_plan_id=plan['id'],p_amount=int(amount))).execute()
            except Exception as exc: show_error(exc); return
            st.session_state['_flash_pago']='Plan y valor actualizados para los próximos cobros.'
            st.rerun()



CHECKOUT_CSS = """<style>
.st-key-checkout_payment_settings {background:#edf2e4;border:1px solid #d9e3c8!important;border-radius:14px;padding:16px;}
[class*="st-key-checkout_student_"] {background:#fff;border:1px solid #dce3d4!important;border-left:4px solid #99b836!important;border-radius:14px;padding:18px;margin-top:4px;}
.checkout-person {font-size:19px;font-weight:700;color:#26351a;line-height:1.4;overflow-wrap:anywhere;}
.checkout-month {font-size:14px;color:#61734e;margin-top:3px;}
.checkout-badge {display:inline-block;padding:4px 9px;border-radius:6px;font-size:12px;font-weight:650;margin:4px 6px 6px 0;}
.checkout-badge.new {background:#eaf2dc;color:#476421;}
.checkout-badge.pending {background:#fff0bd;color:#875a06;}
.checkout-plan {font-size:14px;color:#536147;}
.st-key-checkout_total {background:#26351a;border-radius:12px;padding:16px 20px;color:#fff;margin-top:8px;}
.checkout-total-label {font-size:13px;color:#e0e8d5;}
.checkout-total-value {font-size:28px;font-weight:750;color:#d0ff00;line-height:1.5;}
@media(max-width:700px){[class*="st-key-checkout_student_"]{padding:14px;}.st-key-checkout_payment_settings{padding:12px;}.checkout-person{font-size:18px;}}
</style>"""

@st.dialog('Revisar pagos seleccionados', width='large')
def checkout(cells, request_id, today):
    st.markdown(CHECKOUT_CSS, unsafe_allow_html=True)
    st.caption('Revisa los importes y las fechas antes de confirmar. Puedes ajustar cada cobro aquí.')
    with st.container():
        with st.container(key='checkout_payment_settings', border=True):
            st.markdown('**Datos del pago**')
            common_method, paid_on = payment_fields('sheet_common_'+request_id)
            if len(cells)>1:
                st.caption('La forma de pago que elijas aquí se aplicará a todos los cobros seleccionados. Después puedes cambiarla en cada alumno. Si cambias este selector, se actualizarán todos nuevamente.')
        method_state='checkout_common_applied_'+request_id
        if st.session_state.get(method_state)!=common_method:
            for cell in cells:
                st.session_state['method_'+request_id+'_'+cell['key']]=common_method
            st.session_state[method_state]=common_method
        entries=[]; total=0; next_start={}; blocked=False
        for cell in sorted(cells,key=lambda c:(c['student_id'],c['month'])):
            with st.container(key='checkout_student_'+cell['key'], border=True):
                st.markdown(f'<div class="checkout-person">{escape(cell["name"])}</div><div class="checkout-month">{MESES[int(cell["month"][5:])-1].capitalize()} {cell["month"][:4]}</div>', unsafe_allow_html=True)
                badge = 'Pendiente existente' if cell['payment_ids'] else 'Nuevo plan'
                tone = 'pending' if cell['payment_ids'] else 'new'
                st.markdown(f'<span class="checkout-badge {tone}">{badge}</span> <span class="checkout-plan">{escape(cell["plan"])}</span>', unsafe_allow_html=True)
                a,b=st.columns(2) if len(cells)>1 else (st.container(),None)
                amount=int(a.number_input('Monto en pesos',min_value=0,value=cell['amount'],step=1000,key='amount_'+cell['key']))
                method=common_method
                if len(cells)>1:
                    method=b.selectbox('Forma de pago de este cobro', METODOS,index=None,placeholder='Sin seleccionar',format_func=METODO_TXT.get,key='method_'+request_id+'_'+cell['key'])
                starts=cell['starts_on']
                if not cell['payment_ids']:
                    first=date.fromisoformat(cell['month']+'-01')
                    end=date(first.year,first.month,monthrange(first.year,first.month)[1])
                    suggested=max(date.fromisoformat(starts),next_start.get(cell['student_id'],first))
                    if suggested>end:
                        st.warning('El plan seleccionado antes cubre este mes. Quita este cobro de la selección.')
                        blocked=True
                    else:
                        starts=str(st.date_input('Inicio del plan',value=suggested, min_value=first,max_value=end,key='start_'+cell['key']))
                        next_start[cell['student_id']]=date.fromisoformat(starts)+timedelta(days=cell['validity_days']+1)
            entries.append(dict(student_id=cell['student_id'],month=cell['month']+'-01',payment_ids=cell['payment_ids'],
                expected_amount=cell['expected_amount'] if cell['payment_ids'] else cell['agreed_amount'],amount=amount,
                method=method,paid_on=str(paid_on),plan_id=cell['plan_id'],starts_on=starts))
            total+=amount
        with st.container(key='checkout_total'):
            st.markdown(f'<div class="checkout-total-label">Total a registrar · {len(cells)} cobro(s)</div><div class="checkout-total-value">{clp(total)}</div>',unsafe_allow_html=True)
        if st.button(f'Confirmar {len(cells)} pago(s)',type='primary',width='stretch',disabled=blocked):
            if any(not e['method'] for e in entries): st.error('Selecciona la forma de pago antes de confirmar.'); return
            try:
                db().rpc('register_payment_batch',dict(p_request_id=request_id,p_entries=entries)).execute()
            except Exception as exc: show_error(exc); return
            st.session_state['_flash_pago']=f'{len(entries)} pago(s) registrados · {clp(total)}.'
            st.session_state['sheet_revision']=st.session_state.get('sheet_revision',0)+1
            st.rerun()


@st.dialog('Movimientos del mes',width='medium')
def month_details(cell):
    st.markdown(f"**{cell['name']} · {cell['month']}**")
    from lib.payments import load_payment, concept, movement_date, annul
    from lib.payment_dialogs import _settle_form
    for pid in cell['detail_ids']:
        payment=load_payment(db(),pid)
        if not payment:
            continue
        day=movement_date(payment)
        st.write(f"{concept(payment)} · {clp(payment['amount'])} · {'Pagado' if payment['status']=='paid' else 'Anulado' if payment['status']=='void' else 'Pendiente'}")
        st.caption(f"Fecha: {day:%d/%m/%Y}" if day else 'Sin fecha registrada')
        if payment.get('method'):
            st.caption(METODO_TXT.get(payment['method'],payment['method']))
        if payment['status']=='pending':
            with st.expander('Cobrar este pendiente'):
                _settle_form(payment,'sheet_collect_'+pid)
        elif payment['status']=='paid':
            with st.expander('Corregir: anular este pago'):
                st.caption('El registro conserva su respaldo. Anular el pago no cancela el plan ni elimina sesiones.')
                with st.form('sheet_void_'+pid):
                    reason=st.text_area('Motivo de anulación',max_chars=1000,key='sheet_reason_'+pid)
                    if st.form_submit_button('Confirmar anulación',width='stretch'):
                        if not reason.strip():
                            st.error('Indica el motivo.'); continue
                        try:
                            annul(db(),payment,reason)
                        except Exception as exc:
                            show_error(exc); continue
                        st.session_state['_flash_pago']='Pago anulado con su motivo; el plan se conserva.'
                        st.session_state['sheet_revision']=st.session_state.get('sheet_revision',0)+1
                        st.rerun()
        elif payment.get('void_reason'):
            st.caption(payment['void_reason'])



@st.fragment
def sheet_section(today, service=None, service_data=None):
    """Planilla de OpenBox o, si se indica, la del servicio extra elegido arriba en Pagos."""
    sb=db()
    year_col,_=st.columns([1,4])
    year=int(year_col.number_input('Año de la planilla',min_value=1900,max_value=2100,value=today.year,step=1,key='sheet_year'))
    if service:
        from lib.service_sheet import service_sheet
        service_sheet(service,year,today,service_data)
        return
    try:
        preferences=all_rows(lambda a,b:sb.table('student_billing').select('*').order('student_id').range(a,b))
        students=all_rows(lambda a,b:sb.table('students').select('id,full_name,nickname').eq('active',True).order('full_name').order('id').range(a,b))
        catalog=planes_activos(sb)
        assignments=all_rows(lambda a,b:sb.table('student_plans').select('id,student_id,plan_id,starts_on,expires_on,status').order('id').range(a,b))
        payments=all_rows(lambda a,b:sb.table('payments').select('id,student_id,student_plan_id,service_participant_id,status,amount,billing_month,created_at').in_('status',['paid','pending']).order('id').range(a,b))
    except Exception as exc:
        if getattr(exc,'code','') in ('PGRST205','42703','42P01'):
            st.info('Falta aplicar la actualización de la planilla en Supabase: 20261112d_planilla_pagos.sql. Las otras vistas siguen disponibles.')
        else: show_error(exc)
        return
    rows=build_rows(students,preferences,catalog,assignments,payments,year)
    st.caption('Marca casillas y confirma varios pagos juntos. Pulsa un nombre para cambiar su plan o valor acordado. Para servicios extra, elígelos arriba.')
    result=sheet_component(key=f'payment_sheet_{year}_{st.session_state.get("sheet_revision",0)}',
        data=dict(rows=rows,year=year,month=today.month),on_checkout_change=lambda:None,on_edit_change=lambda:None,on_details_change=lambda:None)
    cells={c['key']:c for row in rows for c in row['cells']}
    if result.checkout:
        selected=[cells[k] for k in dict.fromkeys(result.checkout) if k in cells and cells[k]['selectable']]
        if selected and len(selected)<=100: checkout(selected,str(uuid4()),today)
    if result.edit:
        student=next((s for s in students if s['id']==result.edit),None)
        if student: edit_billing(student,next((p for p in preferences if p['student_id']==student['id']),{}),catalog)
    if result.details and result.details in cells: month_details(cells[result.details])
