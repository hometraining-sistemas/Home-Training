"""Confirmación administrativa de clases y jornadas realizadas por profesores."""
from calendar import monthrange
from datetime import date

import streamlit as st

from lib.payments import all_rows,local_time
from lib.utils import today_cl

MIGRATION='20261113_asistencia_profesores.sql'
SCOPES={'class':'Clase','morning':'Mañana','afternoon':'Tarde','day':'Día completo'}
STATES={'confirmed':'Asistencia confirmada','absent':'Ausencia confirmada','void':'Anulado'}


def records(sb,first,last):
    try:
        return all_rows(lambda a,b:sb.table('teacher_presence').select('*').gte('work_date',str(first)).lte('work_date',str(last)).order('work_date').order('id').range(a,b))
    except Exception as exc:
        if getattr(exc,'code','') in ('42P01','PGRST205'):return None
        raise


def summary(items,profiles):
    result=[]
    for profile in profiles:
        if profile['role']!='teacher':continue
        own=[r for r in items if r['teacher_id']==profile['id']]
        confirmed=[r for r in own if r['status']=='confirmed']
        result.append({'Profesor':profile['full_name'],
                       'Días con asistencia confirmada':len({r['work_date'] for r in confirmed}),
                       'Clases confirmadas':sum(r['scope']=='class' for r in confirmed),
                       'Mañanas confirmadas':sum(r['scope']=='morning' for r in confirmed),
                       'Tardes confirmadas':sum(r['scope']=='afternoon' for r in confirmed),
                       'Días completos confirmados':sum(r['scope']=='day' for r in confirmed),
                       'Registros de ausencia confirmada':sum(r['status']=='absent' for r in own)})
    return result


def display_rows(items,profiles):
    names={p['id']:p['full_name'] for p in profiles}
    return [{'Fecha':r['work_date'],'Profesor':names.get(r['teacher_id'],'Profesor'),
             'Registro':r.get('class_label') or SCOPES[r['scope']],'Estado':STATES[r['status']],
             'Confirmó':names.get(r['confirmed_by'],'Administrador'),
             'Fecha de confirmación':local_time(r['confirmed_at']).strftime('%d/%m/%Y %H:%M'),
             'Observación':r['note']} for r in items]


def save(sb,teacher,day,scope,status,note,session=None):
    return sb.rpc('save_teacher_presence',dict(p_teacher_id=teacher,p_work_date=str(day),p_scope=scope,
                    p_status=status,p_note=note.strip(),p_class_kind=session['kind'] if session else None,
                    p_session_id=session['id'] if session else None)).execute()


def show_error(exc):
    st.error(getattr(exc,'message','No pudimos guardar el registro.') if getattr(exc,'code','')=='P0001'
             else 'No pudimos guardar la confirmación. Actualiza el registro antes de reintentar.')


def presence_panel(sb,profiles):
    st.subheader('Asistencia confirmada de profesores')
    st.caption('El administrador confirma quién impartió una clase o estuvo una mañana, tarde o día completo. Pasar la lista de alumnos no crea esta confirmación automáticamente. Sin confirmar no significa que el profesor faltó.')
    today=today_cl()
    month=st.date_input('Mes del registro',value=today,key='presence_month')
    first=date(month.year,month.month,1);last=date(month.year,month.month,monthrange(month.year,month.month)[1])
    try:items=records(sb,first,last)
    except Exception:
        st.error('No pudimos cargar la asistencia confirmada del equipo.');return
    if items is None:
        st.info(f'Para confirmar clases y jornadas, falta aplicar {MIGRATION} en Supabase.');return
    teachers=[p for p in profiles if p['role']=='teacher']
    if not teachers:st.info('Primero crea una cuenta de profesor.');return
    names={p['id']:p['full_name'] for p in profiles}
    if 'presence_flash' in st.session_state:st.success(st.session_state.pop('presence_flash'))
    st.dataframe(summary(items,profiles),hide_index=True,width='stretch')
    st.caption('Los tipos de registro se muestran por separado: una clase y una mañana de la misma fecha no son dos días asistidos.')
    st.markdown('**Confirmar una clase o jornada**')
    teacher=st.selectbox('Profesor',[p['id'] for p in teachers],format_func=lambda uid:names[uid],key='presence_teacher')
    day=st.date_input('Fecha de asistencia',value=min(month,today),max_value=today,key='presence_day')
    scope=st.selectbox('Qué se confirma',list(SCOPES),format_func=SCOPES.get,key='presence_scope')
    session=None
    if scope=='class':
        from lib.staff_attendance import classes_on
        try:classes=classes_on(sb,day)
        except Exception:
            st.error('No pudimos cargar las clases de esta fecha.');return
        session=st.selectbox('Clase realizada',classes,index=None,format_func=lambda s:f"{s['hour']} · {s['title']}",key='presence_session')
        if not classes:st.info('No hay clases disponibles en esa fecha. Puedes registrar una mañana, tarde o día completo.')
    with st.form('confirm_teacher_presence'):
        status=st.selectbox('Estado',['confirmed','absent'],format_func=STATES.get)
        note=st.text_input('Observación o motivo',max_chars=500)
        if st.form_submit_button('Guardar confirmación',type='primary'):
            if scope=='class' and not session:st.error('Selecciona la clase.');return
            if status=='absent' and len(note.strip())<5:st.error('Indica el motivo de la ausencia (mínimo 5 caracteres).');return
            try:save(sb,teacher,day,scope,status,note,session)
            except Exception as exc:show_error(exc);return
            st.session_state['presence_flash']='Confirmación guardada.'
            st.rerun()
    choice=st.selectbox('Ver registro de',['all']+[p['id'] for p in teachers],format_func=lambda uid:'Todos los profesores' if uid=='all' else names[uid],key='presence_filter')
    selected=items if choice=='all' else [r for r in items if r['teacher_id']==choice]
    data=display_rows(selected,profiles)
    if data:
        st.dataframe(data,hide_index=True,width='stretch')
        from lib.excel_export import excel_book, coerce_rows
        rows=coerce_rows(data,date_cols=('Fecha',),datetime_cols=('Fecha de confirmación',))
        st.download_button('Descargar asistencia en Excel',excel_book({'Asistencia de profesores':rows}),file_name=f'asistencia_profesores_{first:%Y-%m}.xlsx',
                           mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',icon=':material/download:')
        with st.expander('Corregir o anular una confirmación'):
            with st.form('correct_teacher_presence'):
                selected_record=st.selectbox('Registro',selected,index=None,format_func=lambda r:f"{r['work_date']} · {names.get(r['teacher_id'],'Profesor')} · {r.get('class_label') or SCOPES[r['scope']]} · {STATES[r['status']]}")
                new_status=st.selectbox('Nuevo estado',list(STATES),format_func=STATES.get)
                correction_note=st.text_input('Motivo de la corrección',max_chars=500)
                if st.form_submit_button('Guardar corrección'):
                    if not selected_record or len(correction_note.strip())<5:st.error('Selecciona un registro e indica el motivo (mínimo 5 caracteres).');return
                    source=dict(kind=selected_record['class_kind'],id=selected_record['session_id']) if selected_record['scope']=='class' else None
                    try:save(sb,selected_record['teacher_id'],selected_record['work_date'],selected_record['scope'],new_status,correction_note,source)
                    except Exception as exc:show_error(exc);return
                    st.session_state['presence_flash']='Registro actualizado; la corrección queda en el registro de cambios.'
                    st.rerun()
    else:st.info('No hay confirmaciones guardadas para este filtro. No se consideran ausencias automáticamente.')
    with st.expander('Consultar quién pasó las listas de alumnos'):
        if st.toggle('Mostrar listas registradas',key='presence_show_lists'):
            from lib.staff_reporting import staff_report
            staff_report(sb,profiles)
