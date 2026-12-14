"""Evidencia de listas registradas; no infiere asistencia laboral ni remuneraciones."""
from collections import defaultdict

from lib.payments import all_rows, local_time


def batches(sb,table,fields,field,ids,modify=lambda q:q):
    ids=list(dict.fromkeys(ids))
    for start in range(0,len(ids),200):
        batch=ids[start:start+200]
        yield from all_rows(lambda a,b:modify(sb.table(table).select(fields).in_(field,batch)).order('enrollment_id' if table=='activity_attendance' else 'id').range(a,b))


def progress(people):
    total=len(people);marked=sum(p.get('status') in ('present','absent') for p in people)
    if total and marked==total:label,tone='Lista completa','ok'
    elif marked:label,tone='Lista parcial','warn'
    elif not total:label,tone='Sin inscritos','mute'
    else:label,tone='Sin registro','mute'
    return dict(total=total,marked=marked,present=sum(p.get('status')=='present' for p in people),
                label=label,tone=tone,
                recorders=sorted({p['recorded_by'] for p in people if p.get('recorded_by') and p.get('status')}),
                recorded_at=max((str(p['recorded_at']) for p in people if p.get('recorded_at')),default=None))


def class_progress(sb,sessions):
    """Consultas por lotes, sin cargar las fichas de alumnos por cada tarjeta."""
    by_kind=defaultdict(list)
    for s in sessions:by_kind[s['kind']].append(s)
    people=defaultdict(dict)
    for kind,items in by_kind.items():
        ids=[s['id'] for s in items]
        if kind=='open_box':
            for e in batches(sb,'enrollments','id,block_session_id,student_id','block_session_id',ids,lambda q:q.eq('status','enrolled')):
                people[(kind,e['block_session_id'])][e['student_id']]={}
            for a in batches(sb,'attendance','id,block_session_id,student_id,status,recorded_by,recorded_at','block_session_id',ids):
                roster=people[(kind,a['block_session_id'])]
                if a['student_id'] in roster:roster[a['student_id']]=a
        elif kind=='personal':
            for p in batches(sb,'personal_session_students','id,personal_session_id,attended,recorded_by,recorded_at','personal_session_id',ids):
                people[(kind,p['personal_session_id'])][p['id']]=dict(p,status=None if p['attended'] is None else 'present' if p['attended'] else 'absent')
        elif kind=='activity':
            enrolled=list(batches(sb,'activity_enrollments','id,session_id','session_id',ids,lambda q:q.eq('status','enrolled')))
            marks={a['enrollment_id']:a for a in batches(sb,'activity_attendance','enrollment_id,status,recorded_by,recorded_at','enrollment_id',[e['id'] for e in enrolled])}
            for e in enrolled:people[(kind,e['session_id'])][e['id']]=marks.get(e['id'],{})
        else:
            participants=defaultdict(dict)
            for p in batches(sb,'service_participants','id,service_id,active','service_id',[s['service_id'] for s in items]):
                participants[p['service_id']][p['id']]=p
            for s in items:
                people[(kind,s['id'])]={p['id']:{} for p in participants[s['service_id']].values() if p['active']}
            for a in batches(sb,'service_attendance','id,service_session_id,participant_id,status,recorded_by,recorded_at','service_session_id',ids):
                people[(kind,a['service_session_id'])][a['participant_id']]=a
    return {key:progress(list(people[key].values())) for key in ((s['kind'],s['id']) for s in sessions)}


def recorder_label(profile):
    if not profile:return 'Integrante del equipo'
    role='Administrador' if profile.get('role')=='admin' else 'Profesor' if profile.get('role')=='teacher' else 'Equipo'
    return profile['full_name']+' · '+role


def report_rows(sessions,stats,profiles):
    result=[]
    for session in sessions:
        item=stats[(session['kind'],session['id'])]
        result.append({'Fecha de clase':session['day'],'Hora':session['hour'],'Clase':session['title'],
                       'Profesor asignado':(profiles.get(session.get('teacher_id')) or {}).get('full_name','Sin asignar'),
                       'Estado':item['label'],'Inscritos':item['total'],'Registrados':item['marked'],
                       'Presentes':item['present'],
                       'Registró':', '.join(recorder_label(profiles.get(uid)) for uid in item['recorders']) or 'Sin registro',
                       'Último registro':local_time(item['recorded_at']).strftime('%d/%m/%Y %H:%M') if item['recorded_at'] else 'Sin registro'})
    return result


def staff_record_summary(sessions,stats,profiles):
    from lib.utils import today_cl
    today=str(today_cl())
    result=[]
    for uid,profile in profiles.items():
        if profile.get('role') not in ('teacher','admin'):continue
        assigned=[s for s in sessions if s.get('teacher_id')==uid]
        recorded=[s for s in sessions if uid in stats[(s['kind'],s['id'])]['recorders']]
        result.append({'Integrante':recorder_label(profile),'Clases asignadas':len(assigned),
                       'Clases con registros propios':len(recorded),'Días de clase con registros propios':len({s['day'] for s in recorded}),
                       'Asignadas sin registro hasta hoy':sum(s['day']<=today and stats[(s['kind'],s['id'])]['marked']==0 for s in assigned)})
    return result


def staff_report(sb,profiles):
    import streamlit as st
    from calendar import monthrange
    from datetime import date
    from lib.staff_attendance import classes_between
    from lib.utils import today_cl
    st.subheader('Registro de clases del equipo')
    month=st.date_input('Mes a revisar',value=today_cl(),key='staff_report_month')
    first=date(month.year,month.month,1);last=date(month.year,month.month,monthrange(month.year,month.month)[1])
    try:
        sessions=classes_between(sb,first,last);stats=class_progress(sb,sessions)
    except Exception:
        st.error('No pudimos cargar el registro de clases del equipo.');return
    profile_map={p['id']:p for p in profiles}
    st.caption('Muestra la autoría actual de las listas y las fechas de clase. Las correcciones pueden cambiar esa autoría. Sin registro no significa ausencia; registrar alumnos tampoco confirma por sí solo quién impartió la clase. No calcula pagos.')
    st.dataframe(staff_record_summary(sessions,stats,profile_map),hide_index=True,width='stretch')
    choice=st.selectbox('Ver registros de',['all']+[p['id'] for p in profiles],format_func=lambda uid:'Todo el equipo' if uid=='all' else recorder_label(profile_map[uid]),key='staff_report_person')
    selected=sessions if choice=='all' else [s for s in sessions if s.get('teacher_id')==choice or choice in stats[(s['kind'],s['id'])]['recorders']]
    data=report_rows(selected,stats,profile_map)
    st.dataframe(data,hide_index=True,width='stretch')
    if data:
        from lib.excel_export import excel_book, coerce_rows
        rows=coerce_rows(data,date_cols=('Fecha de clase',),time_cols=('Hora',),datetime_cols=('Último registro',))
        st.download_button('Descargar registro en Excel',excel_book({'Registro del equipo':rows}),file_name=f'registro_equipo_{first:%Y-%m}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',icon=':material/download:')
