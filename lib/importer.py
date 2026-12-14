"""Importación masiva desde Excel: formato descargable, revisión fila por fila y guardado.

Todo pasa por los mismos caminos que usa la aplicación (tablas con sus reglas y funciones de
Supabase), así los descuentos de clases, cupos y pagos funcionan igual que al cargar a mano.
Las hojas se procesan en orden de dependencia: lo que se crea en una hoja (por ejemplo, un
alumno nuevo) ya puede usarse en las siguientes del mismo archivo.
"""
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from lib.payments import all_rows, normalized
from lib.plan_admin import validar as validar_plan, guardar as guardar_plan
from lib.utils import TZ

MAX_ROWS = 2000
NS = uuid.UUID('5d0f2a51-7a43-4c4e-9a0d-6f1b2b8f3c11')   # identificadores estables para no duplicar pagos al reintentar
DAYS = {'lun': 1, 'mar': 2, 'mie': 3, 'jue': 4, 'vie': 5, 'sab': 6, 'dom': 7}
DAY_NAMES = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
METHODS = {'efectivo': 'efectivo', 'transferencia': 'transferencia', 'debito': 'debito', 'credito': 'credito', 'otro': 'otro'}
PAY_STATUS = {'pagado': 'paid', 'pendiente': 'pending'}
ATTEND = {'asistio': 'present', 'no asistio': 'absent', 'presente': 'present', 'ausente': 'absent'}
PLAN_KIND = {'openbox': 'open_box', 'open box': 'open_box', 'personalizado': 'personal'}
SLOTS = {'cualquiera': None, 'cualquier horario': None, 'peak': 'peak', 'no peak': 'no_peak'}
BILLING = {'mensual': 'monthly', 'por clase': 'per_class'}
SESSION_STATE = {'programada': 'scheduled', 'realizada': 'done', 'cancelada': 'cancelled'}
YES = {'si', 'sí', 'x', 'verdadero', 'true', '1'}
NO = {'no', 'falso', 'false', '0'}


class RowError(Exception):
    """Problema de una fila: el texto se muestra tal cual al administrador."""


class Skip(Exception):
    """La fila ya está en el sistema: no se vuelve a guardar."""


# =====================================================================
# Lectura de celdas
# =====================================================================
def text(v):
    if v is None:
        return ''
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        return v.strftime('%d/%m/%Y')
    return ' '.join(str(v).split())


def key(v):
    return normalized(text(v))


def to_int(v, label, minimum=0, default=None, maximum=None):
    t = text(v).replace('.', '').replace('$', '').replace(' ', '')
    if not t:
        if default is None:
            raise RowError(f'Falta {label}.')
        return default
    try:
        n = float(t.replace(',', '.'))
    except ValueError:
        raise RowError(f'{label[0].upper() + label[1:]} debe ser un número (escribiste «{text(v)}»).')
    if not n.is_integer() or n < minimum or (maximum is not None and n > maximum):
        rango = f'entre {minimum} y {maximum}' if maximum is not None else f'mayor o igual a {minimum}'
        raise RowError(f'{label[0].upper() + label[1:]} debe ser un número entero {rango}.')
    return int(n)


def to_date(v, label, default=None):
    if v in (None, ''):
        if default is None:
            raise RowError(f'Falta {label}.')
        return default
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and 20000 < v < 80000:          # número de serie de Excel
        return date(1899, 12, 30) + timedelta(days=int(v))
    t = text(v)
    for fmt in ('%d/%m/%Y', '%d-%m-%Y', '%Y-%m-%d', '%d/%m/%y', '%d-%m-%y', '%d.%m.%Y'):
        try:
            return datetime.strptime(t, fmt).date()
        except ValueError:
            pass
    raise RowError(f'{label[0].upper() + label[1:]} no es una fecha válida (usa día/mes/año, por ejemplo 15/03/2026).')


def to_time(v, label, default=None):
    if v in (None, ''):
        if default is None:
            raise RowError(f'Falta {label}.')
        return default
    if isinstance(v, time):
        return v.replace(second=0, microsecond=0)
    if isinstance(v, datetime):
        return v.time().replace(second=0, microsecond=0)
    if isinstance(v, (int, float)) and 0 <= v < 1:                  # fracción del día (formato hora de Excel)
        minutes = round(v * 24 * 60)
        return time(minutes // 60 % 24, minutes % 60)
    t = text(v).lower().replace('.', ':').replace('h', ':').rstrip(':')
    m = re.fullmatch(r'(\d{1,2})(?::(\d{2}))?(?::\d{2})?', t)
    if m and int(m.group(1)) < 24 and int(m.group(2) or 0) < 60:
        return time(int(m.group(1)), int(m.group(2) or 0))
    raise RowError(f'{label[0].upper() + label[1:]} no es una hora válida (usa 24 horas, por ejemplo 18:30).')


def yes_no(v, label, default):
    t = key(v)
    if not t:
        return default
    if t in YES:
        return True
    if t in NO:
        return False
    raise RowError(f'En {label} escribe Sí o No.')


def choice(v, options, label, default=...):
    t = key(v)
    if not t:
        if default is ...:
            raise RowError(f'Falta {label}.')
        return default
    if t not in options:
        raise RowError(f'{label[0].upper() + label[1:]} no es válido: «{text(v)}». Usa una de las opciones de la lista.')
    return options[t]


def weekdays(v, label='los días'):
    t = key(v).replace(' y ', ',').replace(';', ',').replace('/', ',')
    if not t:
        raise RowError(f'Falta {label}.')
    if t in ('todos', 'todos los dias'):
        return [1, 2, 3, 4, 5, 6, 7]
    out = set()
    for part in [p.strip() for p in t.split(',') if p.strip()]:
        span = re.split(r'\s*(?:-| a )\s*', part)
        try:
            ids = [DAYS[s.strip()[:3]] for s in span]
        except KeyError:
            raise RowError(f'No entendí los días «{text(v)}». Escribe, por ejemplo: Lun, Mar, Mié o Lun a Vie.')
        if len(ids) == 2:
            a, b = ids
            out.update(range(a, b + 1) if a <= b else list(range(a, 8)) + list(range(1, b + 1)))
        else:
            out.update(ids)
    return sorted(out)


def money(v, label, default=None):
    return to_int(v, label, 0, default)


# =====================================================================
# Contexto: lo que ya existe en el sistema + lo que crea el mismo archivo
# =====================================================================
class Context:
    def __init__(self, sb, me=None, today=None):
        self.sb, self.me, self.today = sb, me, today or datetime.now(TZ).date()
        self.new = {k: {} for k in ('students', 'plans', 'blocks', 'services', 'activity_sessions')}
        self.seen = {}
        self.refresh()

    def _all(self, table, fields):
        return all_rows(lambda a, b: self.sb.table(table).select(fields).order('id').range(a, b))

    def refresh(self):
        students = self._all('students', 'id,full_name,nickname,active')
        self.by_nick = {key(s['nickname']): s for s in students}
        self.by_name = {}
        for s in students:
            self.by_name.setdefault(key(s['full_name']), []).append(s)
        self.plans = {key(p['name']): p for p in self._all('plans', '*')}
        self.blocks = {key(b['name']): b for b in self._all('blocks', 'id,name,weekdays,start_time,end_time,capacity,teacher_id,active')}
        self.teachers = {key(p['full_name']): p for p in self._all('profiles', 'id,full_name,role,active')}
        self.services = {key(s['name']): s for s in self._all('extra_services', 'id,name,price,price_external,billing_mode,active,activity_id')}
        self.student_plans = {}
        for sp in self._all('student_plans', 'id,student_id,plan_id,starts_on,expires_on,status'):
            self.student_plans.setdefault(sp['student_id'], []).append(sp)

    # ---- búsquedas (se aceptan registros del mismo archivo) ----
    def student(self, v, label='el alumno', required=True):
        k = key(v)
        if not k:
            if required:
                raise RowError(f'Falta {label}.')
            return None
        if k in self.by_nick:
            return self.by_nick[k]
        same = self.by_name.get(k, [])
        if len(same) == 1:
            return same[0]
        if len(same) > 1:
            raise RowError(f'Hay {len(same)} alumnos llamados «{text(v)}». Escribe su apodo para saber cuál es.')
        if k in self.new['students']:
            return self.new['students'][k]
        raise RowError(f'No encontré al alumno «{text(v)}». Revisa el apodo o agrégalo en la hoja Alumnos.')

    def find(self, kind, v, label):
        k = key(v)
        if not k:
            raise RowError(f'Falta {label}.')
        pool = getattr(self, kind)
        if k in pool:
            return pool[k]
        if k in self.new.get(kind, {}):
            return self.new[kind][k]
        names = {'plans': 'el plan', 'blocks': 'el bloque', 'services': 'el servicio'}
        raise RowError(f'No encontré {names.get(kind, label)} «{text(v)}». Revisa que esté escrito igual que en el sistema.')

    def teacher(self, v, required=False):
        k = key(v)
        if not k:
            if required:
                raise RowError('Falta el profesor.')
            return None
        t = self.teachers.get(k)
        if not t:
            raise RowError(f'No encontré al profesor «{text(v)}». Escribe su nombre como aparece en Profesores.')
        return t

    def once(self, sheet, ident, what):
        """Evita filas repetidas dentro del mismo archivo."""
        seen = self.seen.setdefault(sheet, {})
        if ident in seen:
            raise RowError(f'{what} ya aparece en la fila {seen[ident]} de esta hoja.')
        seen[ident] = self.row

    def resolve_id(self, item, table_key):
        """Id real de algo creado antes en el mismo archivo (se vuelve a leer tras guardar)."""
        if item.get('id'):
            return item['id']
        k = key(item.get('nickname') or item.get('name'))
        pool = {'students': self.by_nick, 'plans': self.plans, 'blocks': self.blocks, 'services': self.services}[table_key]
        found = pool.get(k)
        if not found:
            raise RowError('No se pudo guardar porque falló una fila anterior de la que depende.')
        return found['id']


# =====================================================================
# Hojas
# =====================================================================
@dataclass
class Col:
    header: str
    required: bool = False
    help: str = ''
    example: str = ''
    kind: str = 'text'          # text | date | time | int | choice | student | plan | block | teacher | service
    options: tuple = ()


@dataclass
class Sheet:
    name: str
    description: str
    cols: list
    check: object = None        # (ctx, values) -> record ; lanza RowError o Skip
    save: object = None         # (ctx, record) -> texto
    note: str = ''
    rows: list = field(default_factory=list)


def _get(values, header):
    return values.get(header)


# ---------- Planes ----------
def check_plan(ctx, v):
    name = text(v['Nombre'])
    if not name:
        raise RowError('Falta el nombre del plan.')
    ctx.once('Planes', key(name), f'El plan «{name}»')
    if key(name) in ctx.plans:
        raise Skip(f'El plan «{name}» ya existe.')
    clases = key(v['Clases OpenBox'])
    category = choice(v['Tipo'], PLAN_KIND, 'el tipo de plan')
    blocks = [b.strip() for b in re.split(r'[,;]', text(v['Bloques permitidos'])) if b.strip()]
    for b in blocks:
        ctx.find('blocks', b, 'el bloque')
    datos = dict(name=name, category=category, price=money(v['Precio'], 'el precio'),
                 validity_days=to_int(v['Vigencia (días)'], 'la vigencia', 1, 30), months=to_int(v['Meses'], 'los meses', 1, 1),
                 unlimited=clases in ('ilimitadas', 'ilimitado'),
                 open_box_classes=None if clases in ('ilimitadas', 'ilimitado') else to_int(v['Clases OpenBox'], 'las clases OpenBox', 0, 0),
                 personal_classes=to_int(v['Clases personalizadas'], 'las clases personalizadas', 0, 0),
                 recovery_sessions=to_int(v['Sesiones de Recovery'], 'las sesiones de Recovery', 0, 0),
                 max_age=to_int(v['Edad máxima'], 'la edad máxima', 0, 0), weekly_limit=to_int(v['Clases por semana'], 'las clases por semana', 0, 0),
                 allowed_blocks=[text(ctx.find('blocks', b, 'el bloque')['name']) for b in blocks],
                 group_size=to_int(v['Personas por clase'], 'las personas por clase', 1, 1, 2) if category == 'personal' else None,
                 time_slot=choice(v['Horario'], SLOTS, 'el horario', None) if category == 'personal' else None,
                 notes=text(v['Notas']), active=yes_no(v['Disponible'], 'Disponible', True))
    record, error = validar_plan(datos, list(ctx.plans.values()))
    if error:
        raise RowError(error)
    ctx.new['plans'][key(name)] = dict(record)
    return record


def save_plan(ctx, record):
    guardar_plan(ctx.sb, record)
    return f'Plan «{record["name"]}» creado.'


# ---------- Alumnos ----------
EMAIL = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def check_student(ctx, v):
    full = text(v['Nombre completo'])
    if len(full) < 2:
        raise RowError('Falta el nombre completo.')
    nick = text(v['Apodo']) or full.split()[0]
    if key(nick) in ctx.by_nick:
        existing = ctx.by_nick[key(nick)]
        if key(existing['full_name']) == key(full):
            raise Skip(f'«{full}» ya está registrado.')
        raise RowError(f'El apodo «{nick}» ya lo usa {existing["full_name"]}. Escribe otro apodo (cada alumno necesita uno distinto).')
    email = text(v['Correo']).lower()
    if email and not EMAIL.match(email):
        raise RowError(f'El correo «{email}» no parece válido.')
    birth = to_date(v['Fecha de nacimiento'], 'la fecha de nacimiento', False) or None
    if birth and not date(1900, 1, 1) <= birth <= ctx.today:
        raise RowError('Revisa la fecha de nacimiento.')
    ctx.once('Alumnos', key(nick), f'El apodo «{nick}»')
    record = dict(full_name=full, nickname=nick, email=email or None, phone=text(v['Teléfono']) or None,
                  birth_date=birth, active=yes_no(v['Activo'], 'Activo', True))
    ctx.new['students'][key(nick)] = dict(full_name=full, nickname=nick, active=record['active'])
    ctx.new['students'].setdefault(key(full), ctx.new['students'][key(nick)])
    return record


def save_student(ctx, r):
    row = dict(full_name=r['full_name'], nickname=r['nickname'], active=r['active'])
    if ctx.me:
        row['created_by'] = ctx.me
    sid = ctx.sb.table('students').insert(row).execute().data[0]['id']
    if r['email'] or r['phone'] or r['birth_date']:
        contact = {'student_id': sid, 'phone': r['phone'], 'email': r['email']}
        if r['birth_date']:
            contact['birth_date'] = str(r['birth_date'])
        ctx.sb.table('student_contacts').upsert(contact, on_conflict='student_id').execute()
    return f'Alumno «{r["nickname"]}» creado.'


# ---------- Planes y pagos de alumnos ----------
def check_student_plan(ctx, v):
    student = ctx.student(v['Alumno'])
    if student.get('active') is False:
        raise RowError(f'{student["full_name"]} está inactivo. Actívalo antes de asignarle un plan.')
    plan = ctx.find('plans', v['Plan'], 'el plan')
    if plan.get('active') is False:
        raise RowError(f'El plan «{plan["name"]}» está desactivado.')
    start = to_date(v['Fecha de inicio'], 'la fecha de inicio')
    days = to_int(v['Días de vigencia'], 'los días de vigencia', 1, plan.get('validity_days') or 30)
    amount = money(v['Monto'], 'el monto', int(plan.get('price') or 0))
    status = choice(v['Estado del pago'], PAY_STATUS, 'el estado del pago')
    method = choice(v['Medio de pago'], METHODS, 'el medio de pago', None)
    if status == 'paid' and not method:
        raise RowError('Si el pago está Pagado, indica el medio de pago.')
    paid_on = to_date(v['Fecha del pago'], 'la fecha del pago', min(start, ctx.today)) if status == 'paid' else None
    if paid_on and paid_on > ctx.today:
        raise RowError('La fecha del pago no puede estar en el futuro.')
    used = {}
    for col, field_name, total in (('Clases OpenBox ya usadas', 'open_box_used', plan.get('open_box_classes')),
                                   ('Personalizadas ya usadas', 'personal_used', plan.get('personal_classes') or 0),
                                   ('Recovery ya usadas', 'recovery_used', plan.get('recovery_sessions') or 0)):
        n = to_int(v[col], col.lower(), 0, 0)
        if n and total is not None and n > total:
            raise RowError(f'{col} ({n}) supera lo que incluye el plan ({total}).')
        if n:
            used[field_name] = n
    ident = (key(student.get('nickname')), key(plan['name']), start)
    ctx.once('Planes y pagos', ident, 'Este plan para este alumno y fecha')
    ctx.new.setdefault('coverage', {}).setdefault(key(student.get('nickname')), []).append((start, start + timedelta(days=days)))
    if student.get('id') and plan.get('id') and any(sp['plan_id'] == plan['id'] and str(sp['starts_on'])[:10] == str(start)
                                                   for sp in ctx.student_plans.get(student['id'], [])):
        raise Skip(f'{student["full_name"]} ya tiene «{plan["name"]}» desde el {start:%d/%m/%Y}.')
    return dict(student=student, plan=plan, start=start, days=days, amount=amount, status=status, method=method,
                paid_on=paid_on, used=used, request=str(uuid.uuid5(NS, 'plan|' + '|'.join(map(str, ident)))))


def save_student_plan(ctx, r):
    sid = ctx.resolve_id(r['student'], 'students')
    pid = ctx.resolve_id(r['plan'], 'plans')
    result = ctx.sb.rpc('assign_plan_and_payment', dict(
        p_student_id=sid, p_plan_id=pid, p_starts_on=str(r['start']), p_validity_days=r['days'], p_amount=r['amount'],
        p_status=r['status'], p_method=r['method'], p_paid_on=str(r['paid_on']) if r['paid_on'] else None,
        p_request_id=r['request'])).execute().data or {}
    if r['used'] and (result.get('student_plan') or {}).get('id'):
        ctx.sb.table('student_plans').update(r['used']).eq('id', result['student_plan']['id']).execute()
    if result.get('already_saved'):
        return 'Ya estaba guardado; no se duplicó.'
    return f'Plan «{r["plan"]["name"]}» asignado a {r["student"]["full_name"]}.'


# ---------- Horarios OpenBox ----------
def check_block(ctx, v):
    name = text(v['Nombre del bloque']).upper()
    if not name:
        raise RowError('Falta el nombre del bloque.')
    if len(name) > 20:
        raise RowError('El nombre del bloque puede tener hasta 20 caracteres.')
    ctx.once('Horarios OpenBox', key(name), f'El bloque «{name}»')
    if key(name) in ctx.blocks:
        raise Skip(f'El bloque «{name}» ya existe.')
    start, end = to_time(v['Desde'], 'la hora de inicio'), to_time(v['Hasta'], 'la hora de término')
    if end <= start:
        raise RowError('La hora de término debe ser posterior a la de inicio.')
    teacher = ctx.teacher(v['Profesor'])
    record = dict(name=name, weekdays=weekdays(v['Días']), start_time=start.strftime('%H:%M'), end_time=end.strftime('%H:%M'),
                  capacity=to_int(v['Cupos'], 'los cupos', 1, 12, 100), teacher_id=teacher['id'] if teacher else None,
                  cancel_days_before=to_int(v['Días antes para cancelar'], 'los días antes para cancelar', 0, 1, 30),
                  cancel_until=to_time(v['Hora límite para cancelar'], 'la hora límite', time(19, 0)).strftime('%H:%M'),
                  active=yes_no(v['Activo'], 'Activo', True))
    ctx.new['blocks'][key(name)] = dict(record)
    return record


def save_block(ctx, r):
    ctx.sb.table('blocks').insert(r).execute()
    return f'Bloque «{r["name"]}» creado.'


# ---------- Servicios extra ----------
def check_service(ctx, v):
    name = text(v['Nombre del servicio'])
    if not 2 <= len(name) <= 80:
        raise RowError('Escribe un nombre de servicio de entre 2 y 80 caracteres.')
    if key(name) in ('openbox', 'open box', 'personalizado', 'personalizados'):
        raise RowError('OpenBox y personalizados ya tienen su propia sección. Elige otro nombre.')
    ctx.once('Servicios extra', key(name), f'El servicio «{name}»')
    if key(name) in ctx.services:
        raise Skip(f'El servicio «{name}» ya existe.')
    record = dict(name=name, billing_mode=choice(v['Cobro'], BILLING, 'el tipo de cobro'),
                  price=money(v['Precio alumnos'], 'el precio para alumnos'),
                  price_external=money(v['Precio externos'], 'el precio para externos', -1),
                  active=yes_no(v['Activo'], 'Activo', True))
    if record['price_external'] < 0:
        record['price_external'] = None
    ctx.new['services'][key(name)] = dict(record)
    return record


def save_service(ctx, r):
    ctx.sb.rpc('save_extra_service', dict(p_activity_id=None, p_name=r['name'], p_price=r['price'], p_price_external=r['price_external'],
                                          p_billing_mode=r['billing_mode'], p_active=r['active'])).execute()
    return f'Servicio «{r["name"]}» creado.'


# ---------- Horarios de servicios ----------
def _activity_id(ctx, service):
    if service.get('activity_id'):
        return service['activity_id']
    found = ctx.services.get(key(service['name']))
    if not found or not found.get('activity_id'):
        raise RowError('No se pudo guardar porque falló una fila anterior de la que depende.')
    return found['activity_id']


def _service_sessions(ctx, activity_id, starts):
    return ctx.sb.table('activity_sessions').select('id,status,capacity').eq('activity_id', activity_id).eq('starts_at', starts.isoformat()).execute().data


def check_service_session(ctx, v):
    service = ctx.find('services', v['Servicio'], 'el servicio')
    day, hour = to_date(v['Fecha'], 'la fecha'), to_time(v['Hora'], 'la hora')
    starts = datetime.combine(day, hour, TZ)
    ctx.once('Horarios servicios', (key(service['name']), starts), 'Esta clase')
    if service.get('activity_id') and _service_sessions(ctx, service['activity_id'], starts):
        raise Skip(f'La clase de {service["name"]} del {day:%d/%m/%Y} a las {hour:%H:%M} ya existe.')
    teacher = ctx.teacher(v['Profesor'])
    record = dict(service=service, starts=starts, duration=to_int(v['Duración (min)'], 'la duración', 15, 60, 480),
                  capacity=to_int(v['Cupos'], 'los cupos', 1, 12, 100), teacher_id=teacher['id'] if teacher else None)
    ctx.new['activity_sessions'][(key(service['name']), starts)] = record
    return record


def save_service_session(ctx, r):
    ctx.sb.table('activity_sessions').insert(dict(activity_id=_activity_id(ctx, r['service']), starts_at=r['starts'].isoformat(),
                                                  duration_minutes=r['duration'], capacity=r['capacity'], teacher_id=r['teacher_id'])).execute()
    return f'Clase de {r["service"]["name"]} del {r["starts"]:%d/%m/%Y %H:%M} creada.'


# ---------- Asistencia OpenBox ----------
def _covered(ctx, student, day):
    if any(a <= day <= b for a, b in ctx.new.get('coverage', {}).get(key(student.get('nickname')), [])):
        return True
    return any(str(sp['starts_on'])[:10] <= str(day) <= str(sp['expires_on'])[:10] and sp['status'] != 'cancelled'
               for sp in ctx.student_plans.get(student.get('id'), []))


def check_openbox(ctx, v):
    day = to_date(v['Fecha'], 'la fecha')
    block = ctx.find('blocks', v['Bloque'], 'el bloque')
    if day.isoweekday() not in (block.get('weekdays') or []):
        raise RowError(f'El bloque «{block["name"]}» no tiene clases los {["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"][day.weekday()]}.')
    if block.get('active') is False:
        raise RowError(f'El bloque «{block["name"]}» está inactivo.')
    student = ctx.student(v['Alumno'])
    status = choice(v['Asistencia'], ATTEND, 'la asistencia', None)
    ctx.once('Asistencia OpenBox', (key(block['name']), day, key(student.get('nickname'))), 'Este alumno en esta clase')
    record = dict(day=day, block=block, student=student, status=status, warn='')
    if not _covered(ctx, student, day):
        record['warn'] = 'Sin plan vigente ese día: quedará en «Clases por regularizar».'
    return record


def save_openbox(ctx, r):
    from lib.registration_actions import ensure_openbox_session
    block = r['block'] if r['block'].get('id') else ctx.blocks.get(key(r['block']['name']))
    if not block:
        raise RowError('No se pudo guardar porque falló una fila anterior de la que depende.')
    sid = ctx.resolve_id(r['student'], 'students')
    session = ensure_openbox_session(ctx.sb, block, r['day'])
    existing = ctx.sb.table('enrollments').select('id,status').eq('block_session_id', session['id']).eq('student_id', sid).execute().data
    msg = 'Ya estaba inscrito.'
    if not existing:
        row = dict(block_session_id=session['id'], student_id=sid, source='manual')
        if ctx.me:
            row['created_by'] = ctx.me
        ctx.sb.table('enrollments').insert(row).execute()
        msg = 'Inscripción guardada.'
    elif existing[0]['status'] == 'cancelled':
        ctx.sb.table('enrollments').update({'status': 'enrolled'}).eq('id', existing[0]['id']).execute()
        msg = 'Inscripción reactivada.'
    if r['status']:
        ctx.sb.rpc('save_class_attendance', dict(p_kind='open_box', p_session_id=session['id'],
                                                 p_marks=[{'id': sid, 'status': r['status']}])).execute()
        msg += ' Asistencia registrada.'
    return msg


# ---------- Inscripciones y asistencia de servicios ----------
def _person(ctx, v):
    """Alumno si coincide; si no, persona externa (con aviso)."""
    name = text(v)
    if not name:
        raise RowError('Falta la persona.')
    try:
        return ctx.student(name), None
    except RowError as exc:
        if 'Hay ' in str(exc):
            raise
        if len(name) < 2:
            raise RowError('Escribe el nombre de la persona.')
        return None, name


def check_service_enrollment(ctx, v):
    service = ctx.find('services', v['Servicio'], 'el servicio')
    day, hour = to_date(v['Fecha'], 'la fecha'), to_time(v['Hora'], 'la hora')
    starts = datetime.combine(day, hour, TZ)
    planned = (key(service['name']), starts) in ctx.new['activity_sessions']
    if not planned and not (service.get('activity_id') and _service_sessions(ctx, service['activity_id'], starts)):
        raise RowError(f'No hay clase de {service["name"]} el {day:%d/%m/%Y} a las {hour:%H:%M}. Agrégala en la hoja Horarios servicios.')
    student, external = _person(ctx, v['Persona'])
    who = key(student['nickname']) if student else 'ext:' + key(external)
    ctx.once('Inscripciones servicios', (key(service['name']), starts, who), 'Esta persona en esta clase')
    record = dict(service=service, starts=starts, student=student, external=external,
                  status=choice(v['Asistencia'], ATTEND, 'la asistencia', None))
    if external:
        record['warn'] = f'«{external}» no es alumno: se inscribirá como persona externa.'
    return record


def save_service_enrollment(ctx, r):
    sessions = _service_sessions(ctx, _activity_id(ctx, r['service']), r['starts'])
    if not sessions:
        raise RowError('La clase no existe. Revisa la hoja Horarios servicios.')
    session_id = sessions[0]['id']
    q = ctx.sb.table('activity_enrollments').select('id,status').eq('session_id', session_id)
    sid = ctx.resolve_id(r['student'], 'students') if r['student'] else None
    found = (q.eq('student_id', sid) if sid else q.eq('external_name', r['external'])).execute().data
    msg = 'Ya estaba inscrito.'
    if not found:
        row = dict(session_id=session_id, student_id=sid, external_name=None if sid else r['external'])
        if ctx.me:
            row['created_by'] = ctx.me
        found = ctx.sb.table('activity_enrollments').insert(row).execute().data
        msg = 'Inscripción guardada.'
    elif found[0]['status'] == 'cancelled':
        ctx.sb.table('activity_enrollments').update({'status': 'enrolled'}).eq('id', found[0]['id']).execute()
        msg = 'Inscripción reactivada.'
    if r['status']:
        ctx.sb.rpc('save_class_attendance', dict(p_kind='activity', p_session_id=session_id,
                                                 p_marks=[{'id': found[0]['id'], 'status': r['status']}])).execute()
        msg += ' Asistencia registrada.'
    return msg


# ---------- Clases personalizadas ----------
def check_personal(ctx, v):
    teacher = ctx.teacher(v['Profesor'], required=True)
    day, hour = to_date(v['Fecha'], 'la fecha'), to_time(v['Hora'], 'la hora')
    starts = datetime.combine(day, hour, TZ)
    people, warns = [], []
    for col, att in (('Persona 1', 'Asistencia persona 1'), ('Persona 2', 'Asistencia persona 2')):
        if not text(v[col]):
            if col == 'Persona 1':
                raise RowError('Falta la persona 1.')
            continue
        student, external = _person(ctx, v[col])
        if external:
            warns.append(f'«{external}» no es alumno: se registrará como persona externa.')
        people.append(dict(student=student, external=external, status=choice(v[att], ATTEND, att.lower(), None)))
    state = choice(v['Estado'], SESSION_STATE, 'el estado', 'scheduled')
    if state == 'cancelled' and any(p['status'] for p in people):
        raise RowError('Una clase cancelada no puede tener asistencia.')
    ctx.once('Clases personalizadas', (teacher['id'], starts), 'Esta clase del profesor')
    exists = ctx.sb.table('personal_sessions').select('id').eq('teacher_id', teacher['id']).eq('starts_at', starts.isoformat()).execute().data
    if exists:
        raise Skip(f'{teacher["full_name"]} ya tiene una clase el {day:%d/%m/%Y} a las {hour:%H:%M}.')
    return dict(teacher=teacher, starts=starts, duration=to_int(v['Duración (min)'], 'la duración', 15, 60, 480),
                people=people, state=state, notes=text(v['Notas']) or None, warn=' '.join(warns))


def save_personal(ctx, r):
    row = dict(teacher_id=r['teacher']['id'], starts_at=r['starts'].isoformat(), duration_min=r['duration'], notes=r['notes'])
    if ctx.me:
        row['created_by'] = ctx.me
    session = ctx.sb.table('personal_sessions').insert(row).execute().data[0]
    links = ctx.sb.table('personal_session_students').insert([
        {'personal_session_id': session['id'], 'student_id': ctx.resolve_id(p['student'], 'students') if p['student'] else None,
         'external_name': None if p['student'] else p['external']} for p in r['people']]).execute().data
    marks = [{'id': link['id'], 'status': p['status']} for link, p in zip(links, r['people']) if p['status']]
    if marks:
        ctx.sb.rpc('save_class_attendance', dict(p_kind='personal', p_session_id=session['id'], p_marks=marks)).execute()
    if r['state'] != 'scheduled':
        ctx.sb.table('personal_sessions').update({'status': r['state']}).eq('id', session['id']).execute()
    return 'Clase personalizada creada.'


# ---------- Pagos de servicios extra ----------
def check_service_payment(ctx, v):
    service = ctx.find('services', v['Servicio'], 'el servicio')
    student, external = _person(ctx, v['Persona'])
    amount = money(v['Monto'], 'el monto', int((service.get('price') if student else service.get('price_external') or service.get('price')) or 0))
    method = choice(v['Medio de pago'], METHODS, 'el medio de pago')
    paid_on = to_date(v['Fecha del pago'], 'la fecha del pago', ctx.today)
    if paid_on > ctx.today:
        raise RowError('La fecha del pago no puede estar en el futuro.')
    record = dict(service=service, student=student, external=external, amount=amount, method=method, paid_on=paid_on,
                  warn=f'«{external}» no es alumno: se registrará como persona externa.' if external else '')
    who = key(student['nickname']) if student else 'ext:' + key(external)
    if service.get('billing_mode') == 'monthly':
        month = to_date(v['Mes que paga'], 'el mes que paga (cualquier día de ese mes)').replace(day=1)
        record['month'] = month
        ident = (key(service['name']), who, 'mes', month)
    else:
        day, hour = to_date(v['Fecha de la clase'], 'la fecha de la clase'), to_time(v['Hora de la clase'], 'la hora de la clase')
        record['starts'] = datetime.combine(day, hour, TZ)
        ident = (key(service['name']), who, 'clase', record['starts'])
    ctx.once('Pagos servicios', ident, 'Este cobro')
    record['request'] = str(uuid.uuid5(NS, 'svc|' + '|'.join(map(str, ident))))
    return record


def save_service_payment(ctx, r):
    service = ctx.services.get(key(r['service']['name']))
    if not service:
        raise RowError('No se pudo guardar porque falló una fila anterior de la que depende.')
    sid = ctx.resolve_id(r['student'], 'students') if r['student'] else None
    entry = dict(service_id=service['id'], amount=r['amount'], expected_amount=r['amount'], method=r['method'],
                 paid_on=str(r['paid_on']), payment_ids=[])
    if service['billing_mode'] == 'monthly':
        entry.update(month=str(r['month']), student_id=sid, external_name=None if sid else r['external'])
    else:
        sessions = _service_sessions(ctx, service['activity_id'], r['starts'])
        if not sessions:
            raise RowError('No existe esa clase. Agrégala en Horarios servicios e inscribe a la persona.')
        q = ctx.sb.table('activity_enrollments').select('id').eq('session_id', sessions[0]['id'])
        found = (q.eq('student_id', sid) if sid else q.eq('external_name', r['external'])).execute().data
        if not found:
            raise RowError('La persona no está inscrita en esa clase. Agrégala en la hoja Inscripciones servicios.')
        entry['enrollment_id'] = found[0]['id']
    try:
        ctx.sb.rpc('register_service_payment_batch', dict(p_request_id=r['request'], p_entries=[entry])).execute()
    except Exception as exc:
        if 'ya tiene un cobro' in str(getattr(exc, 'message', '') or exc):
            raise Skip('Ese cobro ya estaba registrado.')
        raise
    return 'Pago registrado.'


# =====================================================================
# Definición de hojas (en orden de dependencia)
# =====================================================================
SI_NO = ('Sí', 'No')
SHEETS = [
    Sheet('Planes', 'Catálogo de planes que vende el gimnasio.', [
        Col('Nombre', True, 'Nombre del plan, distinto de los existentes.', 'OpenBox 12 clases'),
        Col('Tipo', True, 'OpenBox o Personalizado.', 'OpenBox', 'choice', ('OpenBox', 'Personalizado')),
        Col('Precio', True, 'Precio en pesos, sin puntos.', '45000', 'int'),
        Col('Vigencia (días)', False, 'Días que dura. Vacío = 30.', '30', 'int'),
        Col('Meses', False, 'Duración en meses. Vacío = 1.', '1', 'int'),
        Col('Clases OpenBox', False, 'Número de clases, o «Ilimitadas». Vacío = 0.', '12'),
        Col('Clases personalizadas', False, 'Vacío = 0.', '0', 'int'),
        Col('Sesiones de Recovery', False, 'Vacío = 0.', '1', 'int'),
        Col('Edad máxima', False, 'Para planes como el Plan Estudiante. Vacío = sin límite.', '', 'int'),
        Col('Clases por semana', False, 'Máximo semanal. Vacío = sin límite.', '3', 'int'),
        Col('Bloques permitidos', False, 'Nombres de bloques separados por coma. Vacío = todos.', ''),
        Col('Personas por clase', False, 'Solo personalizados: 1 o 2.', '', 'int'),
        Col('Horario', False, 'Solo personalizados: Cualquiera, Peak o No peak.', '', 'choice', ('Cualquiera', 'Peak', 'No peak')),
        Col('Notas', False, 'Texto libre.', ''),
        Col('Disponible', False, 'Sí o No. Vacío = Sí.', 'Sí', 'choice', SI_NO),
    ], check_plan, save_plan),
    Sheet('Alumnos', 'Fichas de alumnos con sus datos de contacto.', [
        Col('Nombre completo', True, 'Nombre y apellidos.', 'Valentina Muñoz Rojas'),
        Col('Apodo', False, 'Cómo se anota en WhatsApp. Debe ser único. Vacío = primer nombre.', 'Vale M.'),
        Col('Correo', False, 'Correo electrónico.', 'vale@correo.cl'),
        Col('Teléfono', False, 'Con código de país.', '+56 9 1234 5678'),
        Col('Fecha de nacimiento', False, 'Día/mes/año.', '15/03/2001', 'date'),
        Col('Activo', False, 'Sí o No. Vacío = Sí.', 'Sí', 'choice', SI_NO),
    ], check_student, save_student),
    Sheet('Planes y pagos', 'Planes asignados a cada alumno, con su pago. Sirve para cargar los planes vigentes y el historial.', [
        Col('Alumno', True, 'Apodo (o nombre completo) del alumno.', 'Vale M.', 'student'),
        Col('Plan', True, 'Nombre del plan, igual que en el catálogo.', 'OpenBox 12 clases', 'plan'),
        Col('Fecha de inicio', True, 'Día/mes/año.', '01/12/2026', 'date'),
        Col('Días de vigencia', False, 'Vacío = la vigencia del plan.', '30', 'int'),
        Col('Monto', False, 'Pesos, sin puntos. Vacío = precio del plan.', '45000', 'int'),
        Col('Estado del pago', True, 'Pagado o Pendiente.', 'Pagado', 'choice', ('Pagado', 'Pendiente')),
        Col('Medio de pago', False, 'Obligatorio si está Pagado.', 'Transferencia', 'choice', ('Efectivo', 'Transferencia', 'Débito', 'Crédito', 'Otro')),
        Col('Fecha del pago', False, 'Vacío = fecha de inicio (o hoy si el inicio es futuro).', '01/12/2026', 'date'),
        Col('Clases OpenBox ya usadas', False, 'Solo al traspasar un plan a medio usar. No lo uses si también cargas su asistencia.', '0', 'int'),
        Col('Personalizadas ya usadas', False, 'Igual que la anterior, para clases personalizadas.', '0', 'int'),
        Col('Recovery ya usadas', False, 'Igual que la anterior, para Recovery.', '0', 'int'),
    ], check_student_plan, save_student_plan,
        note='Las clases usadas se descuentan solas al cargar la asistencia. Usa «ya usadas» solo si NO cargas la asistencia de ese plan.'),
    Sheet('Horarios OpenBox', 'Bloques fijos de la semana para OpenBox.', [
        Col('Nombre del bloque', True, 'Hasta 20 caracteres.', 'MAÑANA'),
        Col('Días', True, 'Ej.: Lun a Vie, o Lun, Mié, Vie.', 'Lun a Vie'),
        Col('Desde', True, 'Hora de inicio (24 h).', '09:00', 'time'),
        Col('Hasta', True, 'Hora de término (24 h).', '10:00', 'time'),
        Col('Cupos', False, 'Vacío = 12.', '12', 'int'),
        Col('Profesor', False, 'Nombre como aparece en Profesores.', 'Camila Rojas', 'teacher'),
        Col('Días antes para cancelar', False, 'Vacío = 1.', '1', 'int'),
        Col('Hora límite para cancelar', False, 'Vacío = 19:00.', '20:00', 'time'),
        Col('Activo', False, 'Sí o No. Vacío = Sí.', 'Sí', 'choice', SI_NO),
    ], check_block, save_block),
    Sheet('Servicios extra', 'Yoga, Box, Recovery u otras actividades aparte de OpenBox.', [
        Col('Nombre del servicio', True, 'Distinto de los existentes.', 'Pilates'),
        Col('Cobro', True, 'Mensual o Por clase.', 'Mensual', 'choice', ('Mensual', 'Por clase')),
        Col('Precio alumnos', True, 'Pesos, sin puntos.', '25000', 'int'),
        Col('Precio externos', False, 'Pesos, sin puntos. Vacío = sin precio externo.', '30000', 'int'),
        Col('Activo', False, 'Sí o No. Vacío = Sí.', 'Sí', 'choice', SI_NO),
    ], check_service, save_service),
    Sheet('Horarios servicios', 'Clases de cada servicio extra, una fila por clase.', [
        Col('Servicio', True, 'Nombre del servicio.', 'Yoga', 'service'),
        Col('Fecha', True, 'Día/mes/año.', '15/12/2026', 'date'),
        Col('Hora', True, 'Hora de inicio (24 h).', '19:00', 'time'),
        Col('Duración (min)', False, 'Vacío = 60.', '60', 'int'),
        Col('Cupos', False, 'Vacío = 12.', '12', 'int'),
        Col('Profesor', False, 'Nombre como aparece en Profesores.', 'Matías Fuentes', 'teacher'),
    ], check_service_session, save_service_session),
    Sheet('Asistencia OpenBox', 'Inscripciones y asistencia a bloques OpenBox (pasadas o futuras).', [
        Col('Fecha', True, 'Día/mes/año.', '10/12/2026', 'date'),
        Col('Bloque', True, 'Nombre del bloque.', 'MAÑANA', 'block'),
        Col('Alumno', True, 'Apodo (o nombre completo).', 'Vale M.', 'student'),
        Col('Asistencia', False, 'Asistió, No asistió, o vacío si solo es una reserva.', 'Asistió', 'choice', ('Asistió', 'No asistió')),
    ], check_openbox, save_openbox,
        note='Cada inscripción descuenta una clase del plan vigente del alumno, igual que al inscribirlo a mano.'),
    Sheet('Inscripciones servicios', 'Personas inscritas en clases de servicios extra, con su asistencia.', [
        Col('Servicio', True, 'Nombre del servicio.', 'Yoga', 'service'),
        Col('Fecha', True, 'Día/mes/año de la clase.', '15/12/2026', 'date'),
        Col('Hora', True, 'Hora de la clase (24 h).', '19:00', 'time'),
        Col('Persona', True, 'Apodo del alumno, o nombre de la persona externa.', 'Vale M.', 'student'),
        Col('Asistencia', False, 'Asistió, No asistió, o vacío.', '', 'choice', ('Asistió', 'No asistió')),
    ], check_service_enrollment, save_service_enrollment),
    Sheet('Clases personalizadas', 'Clases de 1 o 2 personas con un profesor.', [
        Col('Profesor', True, 'Nombre como aparece en Profesores.', 'Matías Fuentes', 'teacher'),
        Col('Fecha', True, 'Día/mes/año.', '16/12/2026', 'date'),
        Col('Hora', True, 'Hora de inicio (24 h).', '10:00', 'time'),
        Col('Duración (min)', False, 'Vacío = 60.', '60', 'int'),
        Col('Persona 1', True, 'Apodo del alumno, o nombre de la persona externa.', 'Vale M.', 'student'),
        Col('Asistencia persona 1', False, 'Asistió, No asistió, o vacío.', '', 'choice', ('Asistió', 'No asistió')),
        Col('Persona 2', False, 'Opcional.', '', 'student'),
        Col('Asistencia persona 2', False, 'Asistió, No asistió, o vacío.', '', 'choice', ('Asistió', 'No asistió')),
        Col('Estado', False, 'Programada, Realizada o Cancelada. Vacío = Programada.', 'Programada', 'choice', ('Programada', 'Realizada', 'Cancelada')),
        Col('Notas', False, 'Texto libre.', ''),
    ], check_personal, save_personal),
    Sheet('Pagos servicios', 'Cobros ya pagados de servicios extra.', [
        Col('Servicio', True, 'Nombre del servicio.', 'Yoga', 'service'),
        Col('Persona', True, 'Apodo del alumno, o nombre de la persona externa.', 'Vale M.', 'student'),
        Col('Mes que paga', False, 'Servicios de cobro mensual: cualquier fecha de ese mes.', '01/12/2026', 'date'),
        Col('Fecha de la clase', False, 'Servicios de cobro por clase: fecha de la clase.', '', 'date'),
        Col('Hora de la clase', False, 'Servicios de cobro por clase: hora de la clase.', '', 'time'),
        Col('Monto', False, 'Pesos, sin puntos. Vacío = precio del servicio.', '25000', 'int'),
        Col('Medio de pago', True, 'Efectivo, Transferencia, Débito, Crédito u Otro.', 'Efectivo', 'choice', ('Efectivo', 'Transferencia', 'Débito', 'Crédito', 'Otro')),
        Col('Fecha del pago', False, 'Vacío = hoy.', '05/12/2026', 'date'),
    ], check_service_payment, save_service_payment),
]
# Orden de importación: primero lo que otras hojas necesitan (bloques antes que planes, alumnos antes que sus planes…).
ORDER = ['Horarios OpenBox', 'Servicios extra', 'Planes', 'Alumnos', 'Planes y pagos', 'Horarios servicios',
         'Asistencia OpenBox', 'Inscripciones servicios', 'Clases personalizadas', 'Pagos servicios']
SHEETS.sort(key=lambda s: ORDER.index(s.name))
BY_NAME = {s.name: s for s in SHEETS}


# =====================================================================
# Formato descargable
# =====================================================================
DARK, LIME_SOFT = '26351A', 'E6F6A8'
REQ_FILL = PatternFill('solid', fgColor='26351A')
OPT_FILL = PatternFill('solid', fgColor='55613F')


def reference_lists(ctx):
    pick = lambda items, f: sorted((f(i) for i in items), key=normalized)
    return {
        'Alumnos (apodo)': pick([s for s in ctx.by_nick.values() if s.get('active', True)], lambda s: s['nickname']),
        'Planes': pick([p for p in ctx.plans.values() if p.get('active', True)], lambda p: p['name']),
        'Bloques OpenBox': pick(ctx.blocks.values(), lambda b: b['name']),
        'Profesores': pick([t for t in ctx.teachers.values() if t.get('active', True)], lambda t: t['full_name']),
        'Servicios': pick([s for s in ctx.services.values() if s.get('active', True)], lambda s: s['name']),
    }


LISTAS_NOTE = [
    ('Hoja de consulta: no se importa.', True),
    ('• Muestra cómo están escritos en el sistema los alumnos (apodo), planes, bloques, profesores y servicios.', False),
    ('• Alimenta las listas desplegables de las demás hojas, para elegir en vez de escribir.', False),
    ('• Lo que se escribe aquí no se guarda en el sistema. No hace falta completarla ni borrarla.', False),
    ('• Si agregas algo nuevo en este archivo (por ejemplo, un alumno), escríbelo directamente en su hoja.', False),
]


def template(lists, names=None):
    """Libro .xlsx con instrucciones, una hoja por tipo de dato y listas de referencia."""
    sheets = [s for s in SHEETS if not names or s.name in names]
    wb = Workbook()
    guide = wb.active
    guide.title = 'Instrucciones'
    _guide(guide, sheets)
    ref = wb.create_sheet('Listas')
    ref_cols = {}
    fixed = {'Sí / No': SI_NO}
    for s in sheets:
        for c in s.cols:
            if c.kind == 'choice':
                fixed.setdefault(' / '.join(c.options) if len(c.options) <= 3 else c.header, c.options)
    for i, (title, values) in enumerate(list(lists.items()) + list(fixed.items()), start=1):
        col = get_column_letter(i)
        ref.cell(row=1, column=i, value=title).font = Font(bold=True, color=LIME_SOFT)
        ref.cell(row=1, column=i).fill = REQ_FILL
        for r, value in enumerate(values, start=2):
            ref.cell(row=r, column=i, value=value)
        ref.column_dimensions[col].width = max(16, min(40, max([len(title)] + [len(str(x)) for x in values]) + 2))
        ref_cols[title] = f"Listas!${col}$2:${col}${max(2, len(values) + 1)}"
        if tuple(values) in fixed.values():
            ref_cols[tuple(values)] = ref_cols[title]
    ref.freeze_panes = 'A2'
    # Aviso a la derecha de las listas (sin mover los rangos que usan los desplegables).
    note_col = len(lists) + len(fixed) + 2
    ref.column_dimensions[get_column_letter(note_col)].width = 60
    for r, (line, bold) in enumerate(LISTAS_NOTE, start=1):
        c = ref.cell(row=r, column=note_col, value=line)
        c.font = Font(bold=bold, color=DARK if bold else '55613F', size=12 if bold else 10)
        c.alignment = Alignment(wrap_text=True, vertical='top')
    ref.sheet_properties.tabColor = 'B0B3AD'
    kind_list = {'student': 'Alumnos (apodo)', 'plan': 'Planes', 'block': 'Bloques OpenBox', 'teacher': 'Profesores', 'service': 'Servicios'}
    for s in sheets:
        ws = wb.create_sheet(s.name)
        for i, c in enumerate(s.cols, start=1):
            cell = ws.cell(row=1, column=i, value=c.header + (' *' if c.required else ''))
            cell.fill = REQ_FILL if c.required else OPT_FILL
            cell.font = Font(bold=True, color=LIME_SOFT if c.required else 'FFFFFF')
            cell.alignment = Alignment(vertical='center', wrap_text=True)
            cell.comment = Comment(c.help + (f'\nEjemplo: {c.example}' if c.example else ''), 'Home Training', width=260, height=90)
            letter = get_column_letter(i)
            ws.column_dimensions[letter].width = max(14, min(34, len(c.header) + 6))
            rng = f'{letter}2:{letter}{MAX_ROWS + 1}'
            source = ref_cols.get(kind_list.get(c.kind)) or (ref_cols.get(tuple(c.options)) if c.kind == 'choice' else None)
            if source:
                # Listas del sistema como sugerencia (se puede escribir algo nuevo); opciones fijas, obligatorias.
                strict = c.kind == 'choice'
                dv = DataValidation(type='list', formula1=source, allow_blank=True, showErrorMessage=strict,
                                    errorTitle='Valor no válido', error='Elige una opción de la lista.')
                dv.add(rng)
                ws.add_data_validation(dv)
            if c.kind == 'date':
                for row in range(2, 302):
                    ws[f'{letter}{row}'].number_format = 'DD/MM/YYYY'
            elif c.kind == 'time':
                for row in range(2, 302):
                    ws[f'{letter}{row}'].number_format = 'HH:MM'
        ws.row_dimensions[1].height = 34
        ws.freeze_panes = 'A2'
    wb.move_sheet('Listas', offset=len(sheets))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _guide(ws, sheets):
    ws.sheet_view.showGridLines = False
    ws.column_dimensions['A'].width = 3
    for col, w in zip('BCDE', (30, 14, 62, 26)):
        ws.column_dimensions[col].width = w
    title = ws['B2']
    title.value, title.font = 'Importar datos a Home Training', Font(bold=True, size=18, color=DARK)
    steps = ['1. Completa solo las hojas que necesites. Cada fila es un registro. No cambies los títulos de las columnas.',
             '2. Las columnas con * son obligatorias. Pasa el cursor sobre un título para ver qué escribir.',
             '3. Fechas como día/mes/año (15/03/2026) y horas en formato de 24 horas (18:30). Montos en pesos, sin puntos.',
             '4. Los alumnos, planes, bloques, profesores y servicios se escriben igual que en el sistema (ver hoja Listas).',
             '   Puedes usar en una hoja lo que agregas en otra del mismo archivo (por ejemplo, un alumno nuevo y su plan).',
             '5. Guarda el archivo y súbelo en Más opciones → Importar desde Excel. El sistema lo revisa antes de guardar nada.',
             '6. Lo que ya existe se omite, así que puedes volver a subir el mismo archivo sin duplicar datos.']
    for i, s in enumerate(steps, start=4):
        ws[f'B{i}'] = s
        ws[f'B{i}'].font = Font(size=11, color='2B2E30')
    row = 4 + len(steps) + 1
    ws[f'B{row}'] = 'Hoja «Listas» (solo consulta)'
    ws[f'B{row}'].font = Font(bold=True, size=13, color=DARK)
    row += 1
    for line, _ in LISTAS_NOTE[1:]:
        ws[f'B{row}'] = line
        ws[f'B{row}'].font = Font(size=11, color='2B2E30')
        row += 1
    row += 1
    for s in sheets:
        ws[f'B{row}'] = s.name
        ws[f'B{row}'].font = Font(bold=True, size=13, color=DARK)
        ws[f'D{row}'] = s.description + (f' {s.note}' if s.note else '')
        ws[f'D{row}'].alignment = Alignment(wrap_text=True, vertical='top')
        ws.row_dimensions[row].height = 32 if s.note else 18
        row += 1
        for i, h in enumerate(('Columna', 'Obligatoria', 'Qué escribir', 'Ejemplo')):
            c = ws.cell(row=row, column=2 + i, value=h)
            c.fill, c.font = REQ_FILL, Font(bold=True, color=LIME_SOFT)
        row += 1
        for c in s.cols:
            ws.cell(row=row, column=2, value=c.header)
            ws.cell(row=row, column=3, value='Sí' if c.required else '')
            ws.cell(row=row, column=4, value=c.help).alignment = Alignment(wrap_text=True)
            ws.cell(row=row, column=5, value=c.example)
            row += 1
        row += 1


# =====================================================================
# Lectura y revisión
# =====================================================================
@dataclass
class RowResult:
    sheet: str
    row: int
    status: str                 # ok | skip | error | saved | failed
    message: str = ''
    record: dict = None


def read_book(data):
    """{nombre de hoja: [(fila, {columna: valor})]} de las hojas reconocidas. Lanza ValueError si el archivo no sirve."""
    try:
        wb = load_workbook(BytesIO(data), data_only=True, read_only=True)
    except Exception:
        raise ValueError('No se pudo abrir el archivo. Súbelo en formato Excel (.xlsx), usando el formato descargado.')
    by_key = {key(s.name): s for s in SHEETS}
    out = {}
    for ws in wb.worksheets:
        sheet = by_key.get(key(ws.title))
        if not sheet:
            continue
        rows = ws.iter_rows(values_only=True)
        header = next(rows, None) or ()
        names = {key(c.header): c.header for c in sheet.cols}
        cols = [names.get(key(str(h or '').replace('*', ''))) for h in header]
        missing = [c.header for c in sheet.cols if c.required and c.header not in cols]
        if missing:
            raise ValueError(f'En la hoja «{sheet.name}» faltan las columnas: {", ".join(missing)}. Usa el formato descargado.')
        data_rows = []
        for n, values in enumerate(rows, start=2):
            item = {c: v for c, v in zip(cols, values) if c}
            if all(text(v) == '' for v in item.values()):
                continue
            data_rows.append((n, item))
            if len(data_rows) > MAX_ROWS:
                raise ValueError(f'La hoja «{sheet.name}» tiene más de {MAX_ROWS} filas. Divídela en varios archivos.')
        if data_rows:
            out[sheet.name] = data_rows
    wb.close()
    if not out:
        raise ValueError('El archivo no tiene filas para importar. Completa al menos una hoja del formato.')
    return out


def review(ctx, book):
    """Revisa todas las filas sin guardar nada. Devuelve {hoja: [RowResult]} en orden de importación."""
    report = {}
    for sheet in SHEETS:
        if sheet.name not in book:
            continue
        results = []
        for n, item in book[sheet.name]:
            values = {c.header: item.get(c.header) for c in sheet.cols}
            ctx.row = n
            try:
                record = sheet.check(ctx, values)
                results.append(RowResult(sheet.name, n, 'ok', record.get('warn', '') if isinstance(record, dict) else '', record))
            except Skip as exc:
                results.append(RowResult(sheet.name, n, 'skip', str(exc)))
            except RowError as exc:
                results.append(RowResult(sheet.name, n, 'error', str(exc)))
        report[sheet.name] = results
    return report


def friendly(exc):
    # Solo se muestran los mensajes de la base de datos (vienen en español desde las funciones del sistema).
    msg = str(getattr(exc, 'message', '') or '') or (str(exc) if isinstance(exc, (RuntimeError, ValueError)) else '')
    if 'duplicate key' in msg or '23505' in msg:
        return 'Ya existía en el sistema; no se duplicó.'
    english = ('violates', 'permission', 'relation', 'column', 'null value', 'syntax', 'function', 'invalid input', 'JWT', 'timeout')
    if msg and not any(w in msg for w in english):
        return msg.split('\n')[0][:200]
    return 'No se pudo guardar esta fila. Revisa los datos e inténtalo de nuevo.'


def run(ctx, report, progress=None):
    """Guarda las filas revisadas como «ok». Devuelve la lista de RowResult con el resultado final."""
    todo = [r for rows in report.values() for r in rows if r.status == 'ok']
    done, out, current = 0, [], None
    for r in [x for rows in report.values() for x in rows]:
        if r.status != 'ok':
            out.append(r)
            continue
        if current and current != r.sheet:
            ctx.refresh()                       # lo creado en la hoja anterior ya tiene su id
        current = r.sheet
        try:
            msg = BY_NAME[r.sheet].save(ctx, r.record)
            out.append(RowResult(r.sheet, r.row, 'saved', msg))
        except Skip as exc:
            out.append(RowResult(r.sheet, r.row, 'skip', str(exc)))
        except RowError as exc:
            out.append(RowResult(r.sheet, r.row, 'failed', str(exc)))
        except Exception as exc:
            out.append(RowResult(r.sheet, r.row, 'failed', friendly(exc)))
        done += 1
        if progress:
            progress(done, len(todo))
    ctx.refresh()
    return out


STATUS_TXT = {'ok': 'Lista para importar', 'skip': 'Ya existe (se omite)', 'error': 'Con error', 'saved': 'Guardada', 'failed': 'No se guardó'}


def report_rows(results):
    return [{'Hoja': r.sheet, 'Fila': r.row, 'Resultado': STATUS_TXT[r.status], 'Detalle': r.message} for r in results]
