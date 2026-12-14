"""Cobros de servicios extra (Box, Yoga, Recovery…): filas mensuales o por clase, sin dibujar nada."""
from lib.payments import local_time
from lib.whatsapp import norm

MIGRATION = 'supabase/migrations/20261203_servicios_extra_unificados.sql'
MODES = {'monthly': 'Mensual', 'per_class': 'Por clase'}


def load_services(sb, include_inactive=False):
    """Servicios ligados a una actividad. Lanza la excepción si falta la migración."""
    query = sb.table('extra_services').select('id,name,price,price_external,billing_mode,active,activity_id') \
        .not_.is_('activity_id', 'null').order('name')
    if not include_inactive:
        query = query.eq('active', True)
    return query.execute().data


def price_for(service, is_student):
    external = service.get('price_external')
    return int(service['price'] if is_student or external is None else external)


def _person(student, external_name):
    """Identidad estable de una persona: alumno por id; externo por nombre normalizado."""
    student = student or {}
    if student.get('id'):
        return 'student:' + student['id']
    return 'external:' + norm(external_name or '')


def _from_record(record):
    student = record.get('students') or {}
    sid = record.get('student_id')
    name = student.get('full_name') or record.get('external_name') or 'Sin nombre'
    return dict(identity=_person({'id': sid} if sid else None, record.get('external_name')), student_id=sid,
                external_name=None if sid else record.get('external_name'), name=name,
                nickname=student.get('nickname') or '')


def payment_month(payment):
    if payment.get('billing_month'):
        return str(payment['billing_month'])[:7]
    moment = local_time(payment.get('paid_at') or payment.get('created_at'))
    return moment.strftime('%Y-%m') if moment else ''


def monthly_rows(service, enrollments, participants, payments, year):
    """Una fila por persona inscrita o con cobros en el año; una casilla por mes, igual que OpenBox."""
    people, classes = {}, {}
    by_participant = {p['id']: _from_record(p) for p in participants}
    for enrollment in enrollments:
        if enrollment.get('status', 'enrolled') != 'enrolled':
            continue
        at = local_time((enrollment.get('activity_sessions') or {}).get('starts_at'))
        if not at or at.year != year:
            continue
        person = _from_record(enrollment)
        people.setdefault(person['identity'], person)
        key = (person['identity'], at.strftime('%Y-%m'))
        classes[key] = classes.get(key, 0) + 1
    movements = {}
    for payment in payments:
        person = by_participant.get(payment.get('service_participant_id'))
        month = payment_month(payment)
        if not person or payment['status'] == 'void' or not month.startswith(str(year)):
            continue
        people.setdefault(person['identity'], person)
        movements.setdefault((person['identity'], month), []).append(payment)
    rows = []
    for identity, person in sorted(people.items(), key=lambda item: norm(item[1]['name'])):
        is_student = bool(person['student_id'])
        price = price_for(service, is_student)
        row = dict(id=identity, name=person['name'], nickname=person['nickname'], editable=False,
                   plan=('Alumno' if is_student else 'Externo') + ' · ' + MODES['monthly'], amount=price, cells=[])
        for month in range(1, 13):
            key = f'{year}-{month:02d}'
            found = movements.get((identity, key), [])
            pending = [p for p in found if p['status'] == 'pending']
            paid = [p for p in found if p['status'] == 'paid']
            count = classes.get((identity, key), 0)
            state = 'pending' if pending else 'paid' if paid else 'new'
            value = sum(int(p['amount']) for p in (pending or paid)) if found else price
            row['cells'].append(dict(
                key=f'{identity}:{key}', month=key, state=state, mixed=bool(paid and pending), amount=value,
                selectable=len(pending) == 1 or not found, payment_ids=[p['id'] for p in pending],
                detail_ids=[p['id'] for p in found], expected_amount=value, classes=count,
                note=f"{count} clase{'s' if count != 1 else ''}" if count else '',
                service_id=service['id'], student_id=person['student_id'], external_name=person['external_name'],
                name=person['name'], plan=service['name']))
        rows.append(row)
    return rows


def per_class_rows(service, enrollments, payments, month):
    """Inscripciones del mes (YYYY-MM) con el estado de su cobro."""
    by_enrollment = {}
    for payment in payments:
        if payment.get('activity_enrollment_id') and payment['status'] != 'void':
            by_enrollment.setdefault(payment['activity_enrollment_id'], []).append(payment)
    rows = []
    for enrollment in enrollments:
        at = local_time((enrollment.get('activity_sessions') or {}).get('starts_at'))
        found = by_enrollment.get(enrollment['id'], [])
        if not at or at.strftime('%Y-%m') != month:
            continue
        if enrollment.get('status', 'enrolled') != 'enrolled' and not found:
            continue
        person = _from_record(enrollment)
        pending = [p for p in found if p['status'] == 'pending']
        paid = [p for p in found if p['status'] == 'paid']
        price = price_for(service, bool(person['student_id']))
        value = sum(int(p['amount']) for p in (pending or paid)) if found else price
        rows.append(dict(
            key=enrollment['id'], enrollment_id=enrollment['id'], starts_at=at, name=person['name'],
            identity=person['identity'], session_id=enrollment.get('session_id') or at.isoformat(),
            kind='Alumno' if person['student_id'] else 'Externo',
            cancelled=enrollment.get('status') == 'cancelled',
            state='pending' if pending else 'paid' if paid else 'new', amount=value, expected_amount=value,
            selectable=len(pending) == 1 or not found, payment_ids=[p['id'] for p in pending],
            detail_ids=[p['id'] for p in found], service_id=service['id'],
            month=month, plan=service['name']))
    return sorted(rows, key=lambda r: (r['starts_at'], norm(r['name'])))


DAY_SHORT = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
DAY_LONG = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']


def per_class_grid(service, rows, today=None):
    """Misma forma que la planilla de OpenBox: personas en filas y una columna por clase del mes.

    Devuelve (columnas, filas, índice de la primera clase desde hoy). Todo es serializable a JSON.
    """
    sessions = {}
    for row in rows:
        sessions.setdefault(row['session_id'], row['starts_at'])
    ordered = sorted(sessions.items(), key=lambda item: item[1])
    same_day = {}
    for _, at in ordered:
        same_day[at.date()] = same_day.get(at.date(), 0) + 1
    columns = [dict(id=sid, label=f"{DAY_SHORT[at.weekday()]} {at:%d}" + (f" {at:%H:%M}" if same_day[at.date()] > 1 else ''),
                    title=f"{DAY_LONG[at.weekday()]} {at:%d/%m} · {at:%H:%M}") for sid, at in ordered]
    people = {}
    for row in rows:
        people.setdefault(row['identity'], dict(name=row['name'], kind=row['kind'], cells={}))['cells'][row['session_id']] = row
    grid = []
    for identity, person in sorted(people.items(), key=lambda item: norm(item[1]['name'])):
        is_student = person['kind'] == 'Alumno'
        cells = []
        for column in columns:
            row = person['cells'].get(column['id'])
            if not row:
                cells.append(dict(key=f"{identity}:{column['id']}", state='none', amount=0, selectable=False,
                                  payment_ids=[], detail_ids=[], mixed=False))
                continue
            cells.append(dict(key=row['key'], enrollment_id=row['enrollment_id'], state=row['state'], mixed=False,
                              amount=row['amount'], expected_amount=row['expected_amount'], selectable=row['selectable'],
                              payment_ids=row['payment_ids'], detail_ids=row['detail_ids'], name=row['name'],
                              when=column['title'], month=column['title'], note='cancelada' if row['cancelled'] else '',
                              service_id=row['service_id'], plan=row['plan']))
        grid.append(dict(id=identity, name=person['name'], nickname='', editable=False, amount=price_for(service, is_student),
                         plan=person['kind'] + ' · ' + MODES['per_class'], cells=cells))
    start = next((i for i, (_, at) in enumerate(ordered) if today and at.date() >= today), max(len(ordered) - 1, 0))
    return columns, grid, start


def service_summary(service, enrollments, participants, payments, now):
    """Indicadores de un servicio: cobrado este mes y lo que se debe hasta hoy.

    Por cobrar = pendientes registrados + clases ya realizadas sin cobro (por clase)
    o meses con clases y sin cobro (mensual), del año en curso hasta hoy.
    """
    month_key = now.strftime('%Y-%m')
    owed, people, unpaid = 0, set(), 0
    by_participant = {p['id']: _from_record(p) for p in participants}
    paid_month = 0
    for payment in payments:
        moment = local_time(payment.get('paid_at'))
        if payment['status'] == 'paid' and moment and moment.strftime('%Y-%m') == month_key:
            paid_month += int(payment['amount'])
        if payment['status'] == 'pending':
            owed += int(payment['amount'])
            person = by_participant.get(payment.get('service_participant_id'))
            if person:
                people.add(person['identity'])
    if service['billing_mode'] == 'per_class':
        for month in range(1, now.month + 1):
            for row in per_class_rows(service, enrollments, payments, f'{now.year}-{month:02d}'):
                if row['state'] == 'new' and not row['cancelled'] and row['starts_at'] <= now:
                    owed += row['amount']; unpaid += 1; people.add(row['identity'])
    else:
        for row in monthly_rows(service, enrollments, participants, payments, now.year):
            for cell in row['cells'][:now.month]:
                if cell['state'] == 'new' and cell['classes']:
                    owed += cell['amount']; unpaid += 1; people.add(row['id'])
    return dict(paid_month=paid_month, owed=owed, people=people, unpaid=unpaid)


def batch_entry(cell, service, amount, method, paid_on):
    """Datos que espera register_service_payment_batch para una casilla o inscripción."""
    entry = dict(service_id=service['id'], amount=int(amount), expected_amount=int(cell['expected_amount']),
                 method=method, paid_on=str(paid_on), payment_ids=list(cell['payment_ids']))
    if service['billing_mode'] == 'per_class':
        entry['enrollment_id'] = cell['enrollment_id']
    else:
        entry.update(month=cell['month'] + '-01', student_id=cell.get('student_id'),
                     external_name=cell.get('external_name'))
    return entry
