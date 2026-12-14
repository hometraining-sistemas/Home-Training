"""Agenda y asistencia común a todos los profesores, sin datos de contacto o pagos."""
from collections import Counter
from datetime import date, datetime, time
from html import escape
import logging
from pathlib import Path
from uuid import uuid4

import streamlit as st

from lib.auth import db, current_profile, is_admin
from lib.payments import all_rows, local_time, normalized
from lib.ui import page_header
from lib.utils import TZ, today_cl
from lib.staff_reporting import class_progress, progress, recorder_label

TYPES={'open_box':'OpenBox','personal':'Personalizados','activity':'Servicios extra','service':'Servicios'}
MIGRATION='20261112e_profesores_asistencia.sql'
logger=logging.getLogger(__name__)
ROOT=Path(__file__).resolve().parents[1]


def open_class(session):
    st.switch_page(ROOT/'views/clase_asistencia.py',query_params={
        'modalidad':session['kind'],'clase':session['id'],
        'fecha':str(st.session_state.get('staff_day',today_cl()))})


def back_to_classes():
    st.switch_page(ROOT/'views/asistencia.py')


def remember_agenda():
    # Estos valores sobreviven cuando los widgets de la agenda se desmontan.
    st.session_state['staff_agenda_day']=st.session_state['staff_day']
    st.session_state['staff_agenda_kind']=st.session_state['staff_kind']


def rows(sb, table, fields, modify=lambda q:q):
    return all_rows(lambda a,b:modify(sb.table(table).select(fields)).order('enrollment_id' if table=='activity_attendance' else 'id').range(a,b))


def classes_on(sb, day):
    return classes_between(sb,day,day)


def classes_between(sb, first_day, last_day):
    start=datetime.combine(first_day,time.min,TZ).isoformat(); end=datetime.combine(last_day,time.max,TZ).isoformat()
    result=[]
    blocks=rows(sb,'block_sessions','id,session_date,teacher_id,blocks(name,start_time,end_time)',lambda q:q.eq('status','scheduled').gte('session_date',str(first_day)).lte('session_date',str(last_day)))
    enrolled_counts=Counter()
    block_ids=[s['id'] for s in blocks]
    for offset in range(0,len(block_ids),200):
        enrolled_counts.update(e['block_session_id'] for e in rows(sb,'enrollments','id,block_session_id',lambda q:q.in_('block_session_id',block_ids[offset:offset+200]).eq('status','enrolled')))
    for s in blocks:
        block=s['blocks'];hour=str(block['start_time'])[:5]
        result.append(dict(id=s['id'],kind='open_box',title='OpenBox · '+block['name'],hour=hour,day=s['session_date'],teacher_id=s.get('teacher_id'),enrolled_count=enrolled_counts[s['id']]))
    for table,kind,fields in [('personal_sessions','personal','id,starts_at,teacher_id,status'),('activity_sessions','activity','id,starts_at,teacher_id,status,activities(name)'),('service_sessions','service','id,service_id,starts_at,teacher_id,extra_services(name)')]:
        items=rows(sb,table,fields,lambda q:q.gte('starts_at',start).lte('starts_at',end))
        for s in items:
            if s.get('status')=='cancelled':continue
            title='Clase personalizada' if kind=='personal' else (s.get('activities') or s.get('extra_services') or {}).get('name',TYPES[kind])
            result.append(dict(id=s['id'],kind=kind,title=title,hour=local_time(s['starts_at']).strftime('%H:%M'),day=str(local_time(s['starts_at']).date()),teacher_id=s.get('teacher_id'),service_id=s.get('service_id')))
    return sorted(result,key=lambda s:(s['day'],s['hour'],s['title']))


def roster(sb, session):
    kind=session['kind']; sid=session['id']
    people=[]
    if kind=='open_box':
        enrolled=rows(sb,'enrollments','id,student_id,students(full_name,nickname)',lambda q:q.eq('block_session_id',sid).eq('status','enrolled'))
        attendance=rows(sb,'attendance','id,student_id,status,recorded_by,recorded_at',lambda q:q.eq('block_session_id',sid))
        saved={a['student_id']:a for a in attendance}
    elif kind=='personal':
        enrolled=rows(sb,'personal_session_students','id,student_id,external_name,attended,recorded_by,recorded_at,students(full_name,nickname)',lambda q:q.eq('personal_session_id',sid))
        saved={e['id']:dict(status='present' if e['attended'] else 'absent',recorded_by=e.get('recorded_by'),recorded_at=e.get('recorded_at')) for e in enrolled if e['attended'] is not None}
    elif kind=='activity':
        enrolled=rows(sb,'activity_enrollments','id,student_id,external_name,students(full_name,nickname)',lambda q:q.eq('session_id',sid).eq('status','enrolled'))
        attendance=rows(sb,'activity_attendance','enrollment_id,status,recorded_by,recorded_at',lambda q:q.in_('enrollment_id',[e['id'] for e in enrolled])) if enrolled else []
        saved={a['enrollment_id']:a for a in attendance}
    else:
        attendance=rows(sb,'service_attendance','id,participant_id,status,recorded_by,recorded_at',lambda q:q.eq('service_session_id',sid))
        saved={a['participant_id']:a for a in attendance}
        enrolled=rows(sb,'service_participants','id,student_id,external_name,active,students(full_name,nickname)',lambda q:q.eq('service_id',session['service_id']))
        enrolled=[e for e in enrolled if e['active'] or e['id'] in saved]
    for person in enrolled:
        ref=person['student_id'] if kind=='open_box' else person['id']
        student=person.get('students') or {};old=saved.get(ref,{})
        record={key:old[key] for key in ('status','recorded_by','recorded_at') if key in old}
        people.append(dict(id=ref,student_id=person.get('student_id'),name=student.get('full_name') or person.get('external_name') or 'Sin nombre',nickname=student.get('nickname',''),**record))
    return sorted(people,key=lambda p:normalized(p['name']))


def error_message(exc):
    code=str(getattr(exc,'code','') or '')
    if code in ('PGRST202','42703','42P01','PGRST205','42883'):
        st.info(f'Falta aplicar la actualización de profesores y asistencia: {MIGRATION}.')
    elif code=='P0001':st.error(getattr(exc,'message','No se pudo guardar.'))
    elif code=='23505':st.error('La persona o su apodo ya existe. Búscala en Alumnos existentes o usa un apodo distinto.')
    elif code in ('PGRST301','PGRST302','PGRST303','401'):
        st.error('Tu sesión no es válida o venció. Cierra sesión y vuelve a entrar antes de guardar.')
    elif code in ('42501','403'):
        st.error('La base de datos rechazó la operación por permisos. Pide al administrador que revise tu acceso y la actualización de profesores y asistencia.')
    else:
        st.error('No pudimos confirmar la operación. Vuelve a abrir la clase para revisar si la asistencia quedó guardada antes de reintentar.')
    # No mostrar el mensaje técnico completo: puede incluir datos de alumnos.
    # El código permite diagnosticar el fallo sin exponer la respuesta del servidor.
    safe_code=code if code.isalnum() and len(code)<=12 else 'SIN_CODIGO'
    st.caption(f'Código de diagnóstico: {safe_code}')
    logger.warning('Operación de asistencia rechazada: code=%s exception=%s',safe_code,type(exc).__name__)


@st.dialog('Añadir persona que asistió',width='medium')
def walkin_dialog(session, people, request_id):
    st.caption(f"{session['title']} · {session['hour']}. Las personas seleccionadas se añadirán como presentes, sin crear cobros.")
    mode=st.segmented_control('Persona',['Alumno existente','Persona nueva'],default='Alumno existente',key='walkin_mode_'+request_id) or 'Alumno existente'
    selected=[]
    if mode=='Alumno existente':
        present={p['student_id'] for p in people if p.get('student_id')}
        students=rows(db(),'students','id,full_name,nickname',lambda q:q.eq('active',True))
        students=[s for s in students if s['id'] not in present]
        row_key='walkin_rows_'+request_id
        if row_key not in st.session_state:st.session_state[row_key]=[str(uuid4())]
        row_ids=st.session_state[row_key]
        def remove_row(row_id):
            st.session_state[row_key]=[r for r in st.session_state[row_key] if r!=row_id]
        def add_row():
            st.session_state[row_key]=st.session_state[row_key]+[str(uuid4())]
        for index,row_id in enumerate(row_ids):
            search,remove=st.columns([5,1.5],vertical_alignment='bottom')
            student=search.selectbox('Buscar alumno' if index==0 else f'Buscar alumno {index+1}',students,index=None,format_func=lambda s:s['full_name']+' · '+s['nickname'],key='walkin_student_'+request_id+'_'+row_id)
            if student:selected.append(student)
            remove.button('Quitar',icon=':material/close:',key='walkin_remove_'+row_id,help='Quitar esta fila',disabled=len(row_ids)==1,on_click=remove_row,args=(row_id,))
        limit=max(0,2-len(people)) if session['kind']=='personal' else 20
        st.button('Añadir otro alumno',icon=':material/add:',key='walkin_more_'+request_id,on_click=add_row,disabled=not students or len(row_ids)>=limit,width='stretch')
        if not students:st.info('No hay más alumnos activos disponibles. Puedes crear una ficha nueva.')
        elif session['kind']=='personal':st.caption(f'Esta clase admite {limit} persona(s) más, hasta un máximo de dos.')
        st.caption(f'{len(selected)} alumno(s) seleccionado(s). Las filas vacías se omiten.')
    with st.form('walkin_'+request_id):
        name=nickname=None
        if mode=='Persona nueva':
            st.caption('Se creará una ficha mínima para que el administrador complete sus datos después.')
            name=st.text_input('Nombre completo',max_chars=120)
            nickname=st.text_input('Apodo para identificarlo',max_chars=120)
        if st.form_submit_button('Añadir y marcar presente' if len(selected)<=1 else f'Añadir {len(selected)} alumnos y marcar presentes',type='primary',width='stretch'):
            if mode=='Alumno existente':
                if not selected:st.error('Selecciona al menos un alumno.');return
                if len({s['id'] for s in selected})!=len(selected):st.error('Hay un alumno repetido. Elige personas distintas o quita la fila duplicada.');return
                if session['kind']=='personal' and len(selected)>max(0,2-len(people)):st.error('La clase personalizada admite hasta dos personas en total.');return
            if mode=='Persona nueva' and (len(name.strip())<2 or len(nickname.strip())<2):st.error('Completa el nombre y apodo (mínimo dos caracteres).');return
            completed_key='walkin_completed_'+request_id
            completed=st.session_state.setdefault(completed_key,[])
            targets=selected if mode=='Alumno existente' else [None]
            for student in targets:
                target_id=student['id'] if student else request_id
                if target_id in completed:continue
                try:
                    db().rpc('add_class_walkin',dict(p_kind=session['kind'],p_session_id=session['id'],p_student_id=student['id'] if student else None,p_new_student_id=request_id if not student else None,p_full_name=name,p_nickname=nickname)).execute()
                except Exception as exc:
                    if completed:st.warning(f'Ya se añadieron {len(completed)} persona(s). No se completó el resto; puedes reintentar sin volver a registrar las anteriores.')
                    error_message(exc);return
                completed.append(target_id)
            st.session_state['staff_flash']=f'{len(completed)} persona(s) añadidas y marcadas como presentes.'
            st.rerun(scope='app')


STYLE='''<style>
[class*="st-key-staff_class_"] {background:#fff;border:1px solid #dce3d4;border-radius:14px;padding:16px;}
[class*="st-key-staff_person_"] {background:#fff;border:1px solid #e0e6d9;border-radius:10px;padding:10px 14px;}
.staff-hour{font-size:22px;font-weight:750;color:#34451f}.staff-title{font-size:17px;font-weight:650;color:#26351a;overflow-wrap:anywhere}.staff-meta{font-size:13px;color:#65755a;line-height:1.6}
.st-key-staff_summary{background:#edf2e4;padding:16px;border-radius:12px;}
.st-key-staff_save{position:sticky;bottom:10px;z-index:4;background:#26351a;padding:12px 16px;border-radius:12px;color:white;}
.st-key-staff_save p{color:white}.st-key-staff_save button p{color:#26351a}
@media(max-width:700px){[class*="st-key-staff_person_"]{padding:12px;}.staff-title{font-size:16px;}}
</style>'''


def class_detail(session):
    if st.button('Volver a las clases',icon=':material/arrow_back:'):back_to_classes()
    st.subheader(session['title'])
    st.caption(f"{st.session_state.get('staff_agenda_day',today_cl()):%d/%m/%Y} · {session['hour']} · {TYPES[session['kind']]}")
    people=roster(db(),session); admin=is_admin()
    with st.container(key='staff_summary'):
        marked=sum(bool(p.get('status')) for p in people)
        st.write(f'**{len(people)} personas · {marked} registradas · {len(people)-marked} por marcar**')
        state=progress(people)
        st.markdown(f'<span class="ht-badge {state["tone"]}">{state["label"]}</span>',unsafe_allow_html=True)
        if st.button('Añadir persona sin reserva',icon=':material/person_add:',width='stretch'):
            walkin_dialog(session,people,str(uuid4()))
    if session['kind']=='personal':st.caption('Las clases personalizadas admiten hasta dos personas.')
    if not people:st.info('No hay personas en la lista. Puedes añadir a quienes llegaron sin reserva.')
    profile_rows=rows(db(),'profiles','id,full_name,role')
    profiles={p['id']:p['full_name'] for p in profile_rows}
    profile_roles={p['id']:p.get('role') for p in profile_rows}
    editable=[p for p in people if admin or not p.get('status')]
    def mark_all():
        for p in editable:
            key=f"staff_mark_{session['kind']}_{session['id']}_{p['id']}_{p.get('status','none')}"
            if st.session_state.get(key) is None:st.session_state[key]='present'
    if editable:st.button('Marcar pendientes como presentes',on_click=mark_all,type='tertiary')
    changes=[]
    for person in people:
        key=f"staff_mark_{session['kind']}_{session['id']}_{person['id']}_{person.get('status','none')}"
        with st.container(key='staff_person_'+person['id']):
            name,controls=st.columns([3,2],vertical_alignment='center')
            name.markdown(f'<div class="staff-title">{escape(person["name"])}</div>',unsafe_allow_html=True)
            if person.get('recorded_by'):
                role='Administrador' if profile_roles.get(person['recorded_by'])=='admin' else 'Profesor' if profile_roles.get(person['recorded_by'])=='teacher' else 'Equipo'
                name.caption('Registró: '+profiles.get(person['recorded_by'],'Integrante del equipo')+' · '+role)
            status=controls.pills('Asistencia',['present','absent'],default=person.get('status'),format_func=lambda s:'Asistió' if s=='present' else 'No asistió',key=key,label_visibility='collapsed',disabled=bool(person.get('status')) and not admin)
            if status and status!=person.get('status'):changes.append(dict(id=person['id'],status=status))
    with st.container(key='staff_save'):
        st.write(f'**{len(changes)} registro(s) por guardar**')
        if st.button('Guardar asistencia',type='primary',width='stretch',disabled=not changes):
            try:db().rpc('save_class_attendance',dict(p_kind=session['kind'],p_session_id=session['id'],p_marks=changes)).execute()
            except Exception as exc:error_message(exc);return
            st.session_state['staff_flash']='Asistencia guardada a tu nombre.'
            st.rerun(scope='fragment')
    if not admin:st.caption('Los registros guardados quedan protegidos. El administrador puede corregirlos.')


@st.fragment
def attendance_detail():
    st.markdown(STYLE,unsafe_allow_html=True)
    if 'staff_flash' in st.session_state:st.success(st.session_state.pop('staff_flash'))
    try:
        day=date.fromisoformat(st.query_params.get('fecha',''))
    except ValueError:
        st.info('Abre una clase desde la agenda para registrar asistencia.')
        if st.button('Volver a las clases'):back_to_classes()
        return
    try:
        session=next((s for s in classes_on(db(),day)
                      if s['id']==st.query_params.get('clase') and s['kind']==st.query_params.get('modalidad')),None)
        if session is None:
            st.info('La clase ya no está disponible. Vuelve a la agenda para elegir otra.')
            if st.button('Volver a las clases'):back_to_classes()
            return
        st.session_state['staff_agenda_day']=day
        class_detail(session)
    except Exception as exc:error_message(exc)


@st.fragment
def attendance_portal():
    st.markdown(STYLE,unsafe_allow_html=True)
    if 'staff_flash' in st.session_state:st.success(st.session_state.pop('staff_flash'))
    try:
        page_header('Clases y asistencia','Todas las modalidades y todos los profesores, en una sola agenda')
        a,b=st.columns([1,2])
        day=a.date_input('Fecha',value=st.session_state.get('staff_agenda_day',today_cl()),key='staff_day',format='DD/MM/YYYY')
        kind=b.pills('Modalidad',['all']+list(TYPES),default=st.session_state.get('staff_agenda_kind','all'),key='staff_kind',format_func=lambda k:'Todas' if k=='all' else TYPES[k]) or 'all'
        remember_agenda()
        classes=classes_on(db(),day)
        profiles={p['id']:p for p in rows(db(),'profiles','id,full_name,role')}
        classes=[s for s in classes if kind=='all' or s['kind']==kind]
        states=class_progress(db(),classes)
        st.caption(f'{len(classes)} clase(s). Puedes pasar asistencia aunque la clase esté asignada a otro profesor.')
        if not classes:st.info('No hay clases programadas para esta fecha y modalidad.')
        for session in classes:
            with st.container(key='staff_class_'+session['kind']+'_'+session['id']):
                hour,info,action=st.columns([1,3,1.5],vertical_alignment='center')
                hour.markdown(f'<div class="staff-hour">{session["hour"]}</div>',unsafe_allow_html=True)
                info.markdown(f'<div class="staff-title">{escape(session["title"])}</div><div class="staff-meta">{TYPES[session["kind"]]} · {escape((profiles.get(session["teacher_id"]) or {}).get("full_name","Sin profesor asignado"))}</div>',unsafe_allow_html=True)
                if session['kind']=='open_box':
                    count=session['enrolled_count']
                    info.caption('1 alumno inscrito' if count==1 else f'{count} alumnos inscritos')
                state=states[(session['kind'],session['id'])]
                info.markdown(f'<span class="ht-badge {state["tone"]}">{state["label"]}</span>',unsafe_allow_html=True)
                info.caption(f'{state["marked"]}/{state["total"]} personas registradas')
                if state['recorders']:
                    info.caption('Registró: '+', '.join(recorder_label(profiles.get(uid)) for uid in state['recorders']))
                if action.button('Abrir lista',key='staff_open_'+session['kind']+session['id'],width='stretch'):open_class(session)
    except Exception as exc:error_message(exc)
