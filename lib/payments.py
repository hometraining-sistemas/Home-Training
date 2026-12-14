"""Consultas, fechas y operaciones de pagos manuales."""
from datetime import date, datetime
from uuid import uuid4
import unicodedata

from lib.utils import TZ

PAYMENT_FIELDS = (
    'id,student_id,student_plan_id,service_participant_id,amount,status,method,paid_at,created_at,void_reason,'
    'students(id,full_name,nickname),student_plans(id,plan_name,starts_on,expires_on,status),'
    'service_participants(id,service_id,external_name,students(id,full_name,nickname),extra_services(name))'
)


def all_rows(query_factory, page_size=1000):
    result, offset = [], 0
    while True:
        batch = query_factory(offset, offset + page_size - 1).execute().data or []
        result.extend(batch)
        if len(batch) < page_size:
            return result
        offset += page_size


def period_bounds(year, month=None):
    start = datetime(year, month or 1, 1, tzinfo=TZ)
    end = datetime(year + 1, 1, 1, tzinfo=TZ) if month in (None, 12) else datetime(year, month + 1, 1, tzinfo=TZ)
    return start, end


def load_period(sb, year, month=None, status=None):
    start, end = (value.isoformat() for value in period_bounds(year, month))
    def query(first, last):
        q = sb.table('payments').select(PAYMENT_FIELDS).or_(
            f'and(paid_at.gte.{start},paid_at.lt.{end}),and(paid_at.is.null,created_at.gte.{start},created_at.lt.{end})')
        if status:
            q = q.eq('status', status)
        return q.order('created_at', desc=True).order('id').range(first, last)
    return all_rows(query)


def load_pending(sb, student_id=None):
    def query(first, last):
        q = sb.table('payments').select(PAYMENT_FIELDS).eq('status', 'pending')
        if student_id:
            q = q.eq('student_id', student_id)
        return q.order('created_at').order('id').range(first, last)
    return all_rows(query)


def load_payment(sb, payment_id):
    result = sb.table('payments').select(PAYMENT_FIELDS).eq('id', payment_id).maybe_single().execute()
    return result.data if result else None


def local_time(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    return parsed.replace(tzinfo=TZ) if parsed.tzinfo is None else parsed.astimezone(TZ)


def movement_date(payment):
    value = local_time(payment.get('paid_at') or payment.get('created_at'))
    return value.date() if value else None


def party(payment):
    participant = payment.get('service_participants') or {}
    student = payment.get('students') or participant.get('students') or {}
    name = student.get('full_name') or student.get('nickname') or participant.get('external_name') or 'Sin persona asociada'
    student_id = payment.get('student_id') or student.get('id')
    participant_id = payment.get('service_participant_id') or participant.get('id')
    if student_id:
        identity = 'student:' + student_id
    elif participant_id:
        identity = 'participant:' + participant_id
    else:
        identity = 'payment:' + payment['id']
    return dict(name=name, nickname=student.get('nickname') or '', identity=identity,
                student_id=payment.get('student_id') or student.get('id'))


def concept(payment):
    plan = payment.get('student_plans') or {}
    participant = payment.get('service_participants') or {}
    service = participant.get('extra_services') or {}
    return plan.get('plan_name') or service.get('name') or ('Servicio extra' if payment.get('service_participant_id') else 'Pago sin plan asociado')


def normalized(text):
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold()) if not unicodedata.combining(c))


def matches(payment, query):
    person = party(payment)
    text = normalized(' '.join([person['name'], person['nickname'], concept(payment)]))
    return all(token in text for token in normalized(query).split())


def annual_summary(payments, year):
    people = {}
    for payment in payments:
        if payment['status'] == 'void':
            continue
        day = movement_date(payment)
        if not day or day.year != year:
            continue
        person = party(payment)
        row = people.setdefault(person['identity'], dict(**person, months={}, paid=0, pending=0))
        cell = row['months'].setdefault(day.month, dict(paid=0, pending=0, paid_count=0, pending_count=0))
        status = payment['status']
        if status not in ('paid', 'pending'):
            continue
        amount = int(payment['amount'])
        cell[status] += amount
        cell[status + '_count'] += 1
        row[status] += amount
    return sorted(people.values(), key=lambda row: normalized(row['name']))


def plan_state(plan, today):
    if plan.get('status') == 'cancelled':
        return 'Cancelado'
    if date.fromisoformat(str(plan['expires_on'])[:10]) < today:
        return 'Vencido'
    if date.fromisoformat(str(plan['starts_on'])[:10]) > today:
        return 'Programado'
    return 'Agotado' if plan['status'] == 'exhausted' else 'Vigente'


def create_plan_payment(sb, student_id, plan_id, starts_on, days, amount, status, method=None, paid_on=None, request_id=None):
    return sb.rpc('assign_plan_and_payment', dict(p_student_id=student_id, p_plan_id=plan_id, p_starts_on=str(starts_on),
        p_validity_days=int(days), p_amount=int(amount), p_status=status, p_method=method if status == 'paid' else None,
        p_paid_on=str(paid_on) if paid_on and status == 'paid' else None, p_request_id=str(request_id or uuid4()))).execute().data


def settle(sb, payment, method, paid_on):
    return sb.rpc('settle_payment', dict(p_payment_id=payment['id'], p_method=method, p_paid_on=str(paid_on),
                                      p_expected_amount=payment['amount'])).execute().data


def annul(sb, payment, reason):
    return sb.rpc('void_payment', dict(p_payment_id=payment['id'], p_reason=reason.strip(), p_expected_status=payment['status'])).execute().data
