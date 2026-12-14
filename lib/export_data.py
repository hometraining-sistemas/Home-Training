"""Datos para exportar a Excel: todo en español, con fechas de Chile y sin límite de 1.000 filas."""
from datetime import datetime, time, timedelta

from lib.excel_export import YES_NO, local_date, local_datetime, local_time
from lib.payments import PAYMENT_FIELDS, all_rows, concept, party
from lib.plan_admin import CATEGORIAS, HORARIOS
from lib.planes import METODO_TXT
from lib.utils import DIAS_LARGO, TZ

PAYMENT_STATUS = {'paid': 'Pagado', 'pending': 'Pendiente', 'void': 'Anulado'}
PLAN_STATUS = {'active': 'Vigente', 'exhausted': 'Agotado', 'expired': 'Vencido', 'cancelled': 'Cancelado', 'scheduled': 'Programado'}
ATTENDANCE = {'present': 'Asistió', 'absent': 'No asistió'}
ENROLL_STATUS = {'enrolled': 'Inscrito', 'cancelled': 'Cancelada'}
SESSION_STATUS = {'scheduled': 'Programada', 'cancelled': 'Cancelada', 'done': 'Realizada'}
SOURCES = {'whatsapp': 'Lista de WhatsApp', 'manual': 'Manual (administrador)', 'teacher': 'Agregado por el profesor'}
CREATED_VIA = {'whatsapp': 'Lista de WhatsApp', 'manual': 'Manual', 'import': 'Importación', 'excel': 'Importación'}
ROLES = {'admin': 'Administrador', 'teacher': 'Profesor'}
BILLING = {'monthly': 'Mensual', 'per_class': 'Por clase'}


def _bounds(first, last):
    """Del primer día a las 00:00 hasta el día siguiente al último, en hora de Chile."""
    return (datetime.combine(first, time.min, TZ).isoformat(),
            datetime.combine(last + timedelta(days=1), time.min, TZ).isoformat())


def _rows(sb, table, fields, modify=lambda q: q, order='id'):
    return all_rows(lambda a, b: modify(sb.table(table).select(fields)).order(order).range(a, b))


def _left(total, used):
    """Clases que quedan; None si el plan es ilimitado (por ejemplo, Full)."""
    return None if total is None else max(0, total - (used or 0))


def _people(sb):
    return {p['id']: p['full_name'] for p in _rows(sb, 'profiles', 'id,full_name')}


def students(sb, first=None, last=None, contacts=False):
    base = 'id,full_name,nickname,active,incomplete,created_via,created_at'
    plans = {}
    for plan in _rows(sb, 'student_plans', 'student_id,plan_name,open_box_total,open_box_used,expires_on,status,starts_on',
                      lambda q: q.eq('status', 'active')):
        current = plans.get(plan['student_id'])
        if not current or str(plan['expires_on']) > str(current['expires_on']):
            plans[plan['student_id']] = plan
    if contacts:
        try:
            rows = _rows(sb, 'students', base + ',student_contacts(phone,email,birth_date)')
        except Exception:
            rows = _rows(sb, 'students', base + ',student_contacts(phone,email)')  # sin la migración de fecha de nacimiento
    else:
        rows = _rows(sb, 'students', base)
    out = []
    for s in sorted(rows, key=lambda x: (x['full_name'] or '').lower()):
        plan = plans.get(s['id']) or {}
        row = {'Nombre': s['full_name'], 'Apodo': s['nickname'], 'Activo': YES_NO.get(s.get('active')),
               'Datos incompletos': YES_NO.get(s.get('incomplete')), 'Cómo se registró': CREATED_VIA.get(s.get('created_via'), s.get('created_via') or ''),
               'Registrado el': local_datetime(s.get('created_at')), 'Plan vigente': plan.get('plan_name', ''),
               'Clases OpenBox restantes': (_left(plan['open_box_total'], plan['open_box_used']) if plan['open_box_total'] is not None else 'Ilimitadas') if plan else None,
               'Plan vence el': local_date(plan.get('expires_on'))}
        if contacts:
            contact = s.get('student_contacts') or {}
            contact = contact[0] if isinstance(contact, list) and contact else contact if isinstance(contact, dict) else {}
            row.update({'Teléfono': contact.get('phone') or '', 'Correo': contact.get('email') or '',
                        'Fecha de nacimiento': local_date(contact.get('birth_date'))})
        out.append(row)
    return out


def student_plans(sb, first, last):
    rows = _rows(sb, 'student_plans', 'plan_name,open_box_total,open_box_used,personal_total,personal_used,recovery_total,recovery_used,'
                 'starts_on,expires_on,status,created_at,students(full_name,nickname)',
                 lambda q: q.lte('starts_on', str(last)).gte('expires_on', str(first)))
    return [{'Alumno': (r['students'] or {}).get('full_name'), 'Apodo': (r['students'] or {}).get('nickname'), 'Plan': r['plan_name'],
             'Inicio': local_date(r['starts_on']), 'Vence': local_date(r['expires_on']), 'Estado': PLAN_STATUS.get(r['status'], r['status']),
             'Clases OpenBox': r['open_box_total'] if r['open_box_total'] is not None else 'Ilimitadas', 'OpenBox usadas': r['open_box_used'],
             'OpenBox restantes': _left(r['open_box_total'], r['open_box_used']) if r['open_box_total'] is not None else 'Ilimitadas',
             'Personalizadas': r['personal_total'], 'Personalizadas usadas': r['personal_used'],
             'Recovery': r.get('recovery_total') or 0, 'Recovery usadas': r.get('recovery_used') or 0,
             'Asignado el': local_datetime(r.get('created_at'))}
            for r in sorted(rows, key=lambda x: (str(x['starts_on']), ((x['students'] or {}).get('full_name') or '').lower()))]


def payments(sb, first, last):
    start, end = _bounds(first, last)
    rows = _rows(sb, 'payments', PAYMENT_FIELDS + ',billing_month',
                 lambda q: q.or_(f'and(paid_at.gte.{start},paid_at.lt.{end}),and(paid_at.is.null,created_at.gte.{start},created_at.lt.{end})'))
    out = []
    for p in sorted(rows, key=lambda x: str(x.get('paid_at') or x.get('created_at'))):
        person = party(p)
        kind = 'Servicio extra' if p.get('service_participant_id') else 'Plan' if p.get('student_plan_id') else 'Otro'
        out.append({'Fecha de pago': local_datetime(p.get('paid_at')), 'Registrado el': local_datetime(p.get('created_at')),
                    'Persona': person['name'], 'Apodo': person.get('nickname', ''), 'Tipo': kind, 'Concepto': concept(p),
                    'Mes que paga': local_date(p.get('billing_month')), 'Monto': int(p['amount']),
                    'Forma de pago': METODO_TXT.get(p.get('method'), p.get('method') or ''),
                    'Estado': PAYMENT_STATUS.get(p['status'], p['status']), 'Motivo de anulación': p.get('void_reason') or ''})
    return out


def openbox_attendance(sb, first, last):
    people = _people(sb)
    rows = _rows(sb, 'attendance', 'status,recorded_by,recorded_at,students(full_name,nickname),block_sessions!inner(session_date,blocks(name,start_time))',
                 lambda q: q.gte('block_sessions.session_date', str(first)).lte('block_sessions.session_date', str(last)))
    out = [{'Fecha de la clase': local_date(r['block_sessions']['session_date']), 'Hora': local_time(r['block_sessions']['blocks']['start_time']),
            'Bloque': r['block_sessions']['blocks']['name'], 'Alumno': (r['students'] or {}).get('full_name'), 'Apodo': (r['students'] or {}).get('nickname'),
            'Asistencia': ATTENDANCE.get(r['status'], r['status']), 'Registrada por': people.get(r.get('recorded_by'), ''),
            'Registrada el': local_datetime(r.get('recorded_at'))} for r in rows]
    return sorted(out, key=lambda r: (r['Fecha de la clase'], r['Hora'] or time.min, (r['Alumno'] or '').lower()))


def openbox_enrollments(sb, first, last):
    rows = _rows(sb, 'enrollments', 'status,source,refunded,created_at,students(full_name,nickname),block_sessions!inner(session_date,blocks(name,start_time))',
                 lambda q: q.gte('block_sessions.session_date', str(first)).lte('block_sessions.session_date', str(last)))
    out = [{'Fecha de la clase': local_date(r['block_sessions']['session_date']), 'Hora': local_time(r['block_sessions']['blocks']['start_time']),
            'Bloque': r['block_sessions']['blocks']['name'], 'Alumno': (r['students'] or {}).get('full_name'), 'Apodo': (r['students'] or {}).get('nickname'),
            'Estado': ENROLL_STATUS.get(r.get('status'), r.get('status')),
            'Clase devuelta': YES_NO.get(r.get('refunded')) if r.get('status') == 'cancelled' else '',
            'Cómo se inscribió': SOURCES.get(r.get('source'), r.get('source') or ''), 'Reservada el': local_datetime(r.get('created_at'))} for r in rows]
    return sorted(out, key=lambda r: (r['Fecha de la clase'], r['Hora'] or time.min, (r['Alumno'] or '').lower()))


def service_classes(sb, first, last):
    start, end = _bounds(first, last)
    people = _people(sb)
    sessions = _rows(sb, 'activity_sessions', 'id,starts_at,duration_minutes,capacity,teacher_id,status,activities(name)',
                     lambda q: q.gte('starts_at', start).lt('starts_at', end))
    counts = {}
    ids = [s['id'] for s in sessions]
    for offset in range(0, len(ids), 150):
        for e in _rows(sb, 'activity_enrollments', 'id,session_id', lambda q: q.in_('session_id', ids[offset:offset + 150]).eq('status', 'enrolled')):
            counts[e['session_id']] = counts.get(e['session_id'], 0) + 1
    out = []
    for s in sorted(sessions, key=lambda x: x['starts_at']):
        at = local_datetime(s['starts_at'])
        out.append({'Servicio': (s['activities'] or {}).get('name'), 'Fecha': at.date(), 'Día': DIAS_LARGO[at.weekday()], 'Hora': at.time(),
                    'Duración (min)': s['duration_minutes'], 'Cupos': s['capacity'], 'Inscritos': counts.get(s['id'], 0),
                    'Cupos libres': max(s['capacity'] - counts.get(s['id'], 0), 0), 'Profesor': people.get(s.get('teacher_id'), 'Sin asignar'),
                    'Estado': SESSION_STATUS.get(s['status'], s['status'])})
    return out


def service_enrollments(sb, first, last):
    start, end = _bounds(first, last)
    rows = _rows(sb, 'activity_enrollments',
                 'id,status,external_name,created_at,students(full_name,nickname),activity_sessions!inner(starts_at,activities(name))',
                 lambda q: q.gte('activity_sessions.starts_at', start).lt('activity_sessions.starts_at', end))
    ids = [r['id'] for r in rows]
    marks, paid = {}, {}
    for offset in range(0, len(ids), 150):
        chunk = ids[offset:offset + 150]
        for a in _rows(sb, 'activity_attendance', 'enrollment_id,status', lambda q: q.in_('enrollment_id', chunk), order='enrollment_id'):
            marks[a['enrollment_id']] = a['status']
        try:
            for p in _rows(sb, 'payments', 'activity_enrollment_id,status,amount', lambda q: q.in_('activity_enrollment_id', chunk).neq('status', 'void')):
                paid[p['activity_enrollment_id']] = p
        except Exception:
            pass  # Sin la migración de servicios no existe el vínculo pago-inscripción.
    out = []
    for r in rows:
        at = local_datetime(r['activity_sessions']['starts_at'])
        student = r.get('students') or {}
        payment = paid.get(r['id'])
        out.append({'Servicio': (r['activity_sessions'].get('activities') or {}).get('name'), 'Fecha de la clase': at.date(),
                    'Hora': at.time(), 'Persona': student.get('full_name') or r.get('external_name'), 'Apodo': student.get('nickname', ''),
                    'Tipo': 'Alumno' if student else 'Externo', 'Inscripción': ENROLL_STATUS.get(r['status'], r['status']),
                    'Asistencia': ATTENDANCE.get(marks.get(r['id']), 'Sin marcar'),
                    'Cobro de la clase': PAYMENT_STATUS.get(payment['status']) if payment else 'Sin cobro por clase',
                    'Inscrita el': local_datetime(r.get('created_at'))})
    return sorted(out, key=lambda r: (r['Fecha de la clase'], r['Hora'], (r['Persona'] or '').lower()))


def personal_classes(sb, first, last):
    start, end = _bounds(first, last)
    people = _people(sb)
    rows = _rows(sb, 'personal_sessions', 'id,starts_at,duration_min,teacher_id,status,notes,personal_session_students(external_name,attended,students(full_name,nickname))',
                 lambda q: q.gte('starts_at', start).lt('starts_at', end))
    out = []
    for r in sorted(rows, key=lambda x: x['starts_at']):
        at = local_datetime(r['starts_at'])
        base = {'Fecha': at.date(), 'Día': DIAS_LARGO[at.weekday()], 'Hora': at.time(), 'Duración (min)': r.get('duration_min'),
                'Profesor': people.get(r.get('teacher_id'), 'Sin asignar'), 'Estado de la clase': SESSION_STATUS.get(r.get('status'), r.get('status'))}
        attendees = r.get('personal_session_students') or [{}]
        for a in attendees:
            student = a.get('students') or {}
            out.append({**base, 'Alumno': student.get('full_name') or a.get('external_name') or '',
                        'Tipo': 'Alumno' if student else ('Externo' if a.get('external_name') else ''),
                        'Asistencia': '' if not a else ('Sin marcar' if a.get('attended') is None else 'Asistió' if a['attended'] else 'No asistió'),
                        'Notas': r.get('notes') or ''})
    return out


def schedules(sb, first=None, last=None):
    people = _people(sb)
    rows = _rows(sb, 'blocks', 'name,weekdays,start_time,end_time,capacity,teacher_id,active')
    return [{'Bloque': b['name'], 'Días': ', '.join(DIAS_LARGO[d - 1] for d in sorted(b['weekdays'] or [])),
             'Inicio': local_time(b['start_time']), 'Término': local_time(b['end_time']), 'Cupos': b['capacity'],
             'Profesor': people.get(b.get('teacher_id'), 'Sin asignar'), 'Activo': YES_NO.get(b.get('active'))}
            for b in sorted(rows, key=lambda x: str(x['start_time']))]


def plan_catalog(sb, first=None, last=None):
    rows = _rows(sb, 'plans', '*')
    return [{'Plan': p['name'], 'Tipo': CATEGORIAS.get(p.get('category'), 'OpenBox'), 'Precio': int(p.get('price') or 0),
             'Duración (meses)': p.get('months') or 1, 'Vigencia (días)': p.get('validity_days'),
             'Clases OpenBox': p['open_box_classes'] if p.get('open_box_classes') is not None else 'Ilimitadas',
             'Clases personalizadas': p.get('personal_classes') or 0, 'Sesiones de Recovery': p.get('recovery_sessions') or 0,
             'Clases por semana': p.get('weekly_limit') or 'Sin límite', 'Edad máxima': p.get('max_age') or 'Sin límite',
             'Bloques permitidos': ', '.join(p.get('allowed_blocks') or []) or 'Todos',
             'Personas por clase': p.get('group_size') or '', 'Horario': HORARIOS.get(p.get('time_slot'), 'Cualquier horario'),
             'Notas': p.get('notes') or '', 'Activo': YES_NO.get(p.get('active'))}
            for p in sorted(rows, key=lambda x: (not x.get('active'), x['name']))]


def services_catalog(sb, first=None, last=None):
    try:
        rows = _rows(sb, 'extra_services', 'name,price,price_external,billing_mode,active')
    except Exception:
        rows = _rows(sb, 'extra_services', 'name,price,price_external,active')
    return [{'Servicio': s['name'], 'Cobro': BILLING.get(s.get('billing_mode'), 'Por clase'), 'Precio alumnos': int(s.get('price') or 0),
             'Precio externos': int(s['price_external']) if s.get('price_external') is not None else int(s.get('price') or 0),
             'Activo': YES_NO.get(s.get('active'))} for s in sorted(rows, key=lambda x: x['name'])]


def team(sb, first=None, last=None):
    rows = _rows(sb, 'profiles', 'full_name,role,active,created_at')
    return [{'Nombre': p['full_name'], 'Rol': ROLES.get(p.get('role'), p.get('role')), 'Activo': YES_NO.get(p.get('active')),
             'Creado el': local_datetime(p.get('created_at'))} for p in sorted(rows, key=lambda x: (x['full_name'] or '').lower())]


# Nombre visible → (función, usa el rango de fechas)
DATASETS = {
    'Alumnos': (students, False),
    'Planes de alumnos': (student_plans, True),
    'Pagos': (payments, True),
    'Asistencia OpenBox': (openbox_attendance, True),
    'Inscripciones OpenBox': (openbox_enrollments, True),
    'Servicios extra · inscripciones': (service_enrollments, True),
    'Servicios extra · clases': (service_classes, True),
    'Clases personalizadas': (personal_classes, True),
    'Horarios OpenBox': (schedules, False),
    'Catálogo de planes': (plan_catalog, False),
    'Servicios y precios': (services_catalog, False),
    'Equipo': (team, False),
}
