"""Revisión de consumos y cobertura de OpenBox, sin modificar planes ni crear deudas."""
from collections import defaultdict
from datetime import timedelta
from lib.payments import all_rows


def relevant_plan(plans,today):
    available=[p for p in plans if p['status']!='cancelled']
    current=[p for p in available if str(p['starts_on'])<=str(today)<=str(p['expires_on'])]
    if current:return max(current,key=lambda p:(p['status']=='active',str(p['expires_on']),str(p['starts_on'])))
    future=[p for p in available if str(p['starts_on'])>str(today)]
    if future:return min(future,key=lambda p:str(p['starts_on']))
    return max(available,key=lambda p:(str(p['expires_on']),str(p['starts_on'])),default=None)


def remaining(plan,kind='open_box'):
    total=plan[kind+'_total'];used=plan[kind+'_used']
    return None if total is None else max(0,total-used)


def coverage_reason(student_id,day,plan_id,plans):
    plan=plans.get(plan_id)
    if not plan:return 'Sin plan asociado'
    if plan['student_id']!=student_id:return 'Plan de otro alumno'
    if plan['status']=='cancelled':return 'Plan cancelado'
    if not str(plan['starts_on'])<=day<=str(plan['expires_on']):return 'Fuera de vigencia'
    return None


def review_usage(enrollments,attendance,plans,today):
    plan_map={p['id']:p for p in plans};by_student=defaultdict(lambda:dict(present_uncovered=0,reservations_uncovered=0,excess=0,details=[]))
    saved={(a['block_session_id'],a['student_id']):a for a in attendance}
    seen=set()
    for e in enrollments:
        if e['status']!='enrolled':continue
        key=(e['block_session_id'],e['student_id']);seen.add(key)
        session=e.get('block_sessions') or {};day=str(session.get('session_date',''))[:10]
        if not day:continue
        reason=coverage_reason(e['student_id'],day,e.get('student_plan_id'),plan_map)
        if not reason:continue
        item=by_student[e['student_id']];mark=saved.get(key,{})
        present=mark.get('status')=='present'
        item['reservations_uncovered']+=1
        item['present_uncovered']+=int(present)
        item['details'].append({'Fecha':day,'Bloque':(session.get('blocks') or {}).get('name',''),
                                'Estado':'Asistió' if present else 'No asistió' if mark.get('status')=='absent' else 'Reserva futura' if day>str(today) else 'Sin marcar',
                                'Revisión':reason})
    # Conserva también las asistencias antiguas sin una inscripción vigente.
    for a in attendance:
        if a['status']!='present' or (a['block_session_id'],a['student_id']) in seen:continue
        session=a.get('block_sessions') or {};day=str(session.get('session_date',''))[:10]
        if not day:continue
        reason=coverage_reason(a['student_id'],day,a.get('student_plan_id'),plan_map)
        if not reason:continue
        item=by_student[a['student_id']];item['present_uncovered']+=1
        item['details'].append({'Fecha':day,'Bloque':(session.get('blocks') or {}).get('name',''),'Estado':'Asistió','Revisión':reason})
    for p in plans:
        if p['status']=='cancelled':continue
        excess=sum(max(0,p.get(kind+'_used',0)-p[kind+'_total']) for kind in ('open_box','personal') if p.get(kind+'_total') is not None)
        by_student[p['student_id']]['excess']+=excess
    return dict(by_student)


def load_usage_review(sb,plans,today,student_id=None):
    def get(table,fields):
        return all_rows(lambda a,b:(sb.table(table).select(fields).eq('student_id',student_id) if student_id else sb.table(table).select(fields)).order('id').range(a,b))
    enrollment_fields='id,student_id,block_session_id,student_plan_id,status,block_sessions(session_date,blocks(name))'
    attendance_fields='id,student_id,block_session_id,student_plan_id,status,block_sessions(session_date,blocks(name))'
    return review_usage(get('enrollments',enrollment_fields),get('attendance',attendance_fields),plans,today)


def review_text(item):
    messages=[]
    if item.get('present_uncovered'):messages.append(f"{item['present_uncovered']} asistencia(s) por regularizar")
    if item.get('reservations_uncovered'):messages.append(f"{item['reservations_uncovered']} reserva(s) sin respaldo de plan")
    if item.get('excess'):messages.append(f"{item['excess']} clase(s) sobre el total del plan")
    return messages


def load_current_plans(sb,student_ids,first_day):
    """Planes vigentes desde first_day y los vencidos en los últimos 120 días (para avisar planes vencidos), por alumno."""
    ids=[i for i in dict.fromkeys(student_ids) if i];out=defaultdict(list)
    for start in range(0,len(ids),150):
        chunk=ids[start:start+150]
        for p in all_rows(lambda a,b:sb.table('student_plans').select('id,student_id,status,starts_on,expires_on,open_box_total,open_box_used')
                          .in_('student_id',chunk).gte('expires_on',str(first_day-timedelta(days=120))).order('id').range(a,b)):
            out[p['student_id']].append(p)
    return out


def classes_left(plans,day):
    """Texto y tono con las clases OpenBox que le quedan al alumno para una fecha de clase.

    Usa el mismo criterio de la base de datos: el plan vigente que vence antes y aún tiene saldo.
    """
    day=str(day)
    current=[p for p in plans if p.get('status')!='cancelled' and str(p['starts_on'])<=day<=str(p['expires_on'])]
    if not current:return 'Sin plan vigente','warn'
    if any(p['open_box_total'] is None for p in current):return 'Clases ilimitadas','ok'
    left=sum(remaining(p) for p in current)
    if left==0:return 'Sin clases disponibles','warn'
    return ('Le queda 1 clase' if left==1 else f'Le quedan {left} clases'),'ok'


def plan_status(plans,day):
    """Estado del plan OpenBox para una fecha de clase: clases que quedan, usadas y total, o si está vencido."""
    day=str(day)
    valid=[p for p in plans if p.get('status')!='cancelled']
    current=[p for p in valid if str(p['starts_on'])<=day<=str(p['expires_on'])]
    if not current:
        if any(str(p['expires_on'])<day for p in valid):
            return dict(kind='expired',text='Plan vencido',left=0,total=0,used=0)
        return dict(kind='none',text='Sin plan vigente',left=0,total=0,used=0)
    used=sum(p.get('open_box_used') or 0 for p in current)
    if any(p['open_box_total'] is None for p in current):
        return dict(kind='unlimited',text='Clases ilimitadas',left=None,total=None,used=used)
    total=sum(p['open_box_total'] for p in current);left=sum(remaining(p) for p in current)
    return dict(kind='empty' if left==0 else 'ok',text='Sin clases disponibles' if left==0 else ('Le queda 1 clase' if left==1 else f'Le quedan {left} clases'),
                left=left,total=total,used=used)
