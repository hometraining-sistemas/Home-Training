"""Clases grupales e inscripciones por sesión (independientes de los planes OpenBox)."""
from datetime import datetime, time, timedelta

from postgrest.exceptions import APIError

from lib.utils import TZ

MIGRATION = 'supabase/migrations/20261112_actividades_inscripciones.sql'


def available_activities(sb):
    """None solo cuando falta la migración; otros fallos deben mostrarse."""
    try:
        return sb.table('activities').select('id,name').eq('active', True).order('name').execute().data
    except APIError as exc:
        if exc.code in ('PGRST205', '42P01'):
            return None
        raise


def sessions_on(sb, day, activity_id=None):
    start = datetime.combine(day, time.min, TZ)
    end = datetime.combine(day + timedelta(days=1), time.min, TZ)
    query = sb.table('activity_sessions').select('id,activity_id,starts_at,duration_minutes,capacity,teacher_id,activities(name),profiles(full_name)') \
        .eq('status', 'scheduled').gte('starts_at', start.isoformat()).lt('starts_at', end.isoformat()).order('starts_at')
    if activity_id:
        query = query.eq('activity_id', activity_id)
    return query.execute().data


def group_class_days(sessions):
    """[(fecha local, ['19:00', …])] ordenado: solo los días que realmente tienen clases."""
    days = {}
    for session in sessions:
        at = datetime.fromisoformat(session['starts_at'].replace('Z', '+00:00')).astimezone(TZ)
        days.setdefault(at.date(), set()).add(at.strftime('%H:%M'))
    return [(day, sorted(hours)) for day, hours in sorted(days.items())]


def upcoming_class_days(sb, activity_id, first_day, days=120):
    """Días con clases programadas de una actividad, desde first_day (incluido)."""
    start = datetime.combine(first_day, time.min, TZ)
    end = datetime.combine(first_day + timedelta(days=days), time.min, TZ)
    rows = sb.table('activity_sessions').select('starts_at').eq('activity_id', activity_id).eq('status', 'scheduled') \
        .gte('starts_at', start.isoformat()).lt('starts_at', end.isoformat()).order('starts_at').execute().data
    return group_class_days(rows)


def session_label(session):
    at = datetime.fromisoformat(session['starts_at'].replace('Z', '+00:00')).astimezone(TZ)
    return f"{session['activities']['name']} · {at:%d/%m/%Y %H:%M}"


def weekly_sessions(activity_id, first_day, hour, count, capacity, duration, teacher_id=None, weekdays=None):
    """Una clase puntual o varias semanales, con sus fechas explícitas antes de guardar.

    Sin weekdays se repite el día de first_day. Con weekdays (1=lunes … 7=domingo) se crea
    una clase por cada día elegido durante `count` semanas, desde first_day inclusive.
    """
    if not weekdays:
        days = [first_day + timedelta(weeks=i) for i in range(count)]
    else:
        days = sorted(first_day + timedelta(days=(wd - first_day.isoweekday()) % 7, weeks=i)
                      for i in range(count) for wd in set(weekdays))
    return [{'activity_id': activity_id, 'starts_at': datetime.combine(day, hour, TZ).isoformat(),
             'capacity': capacity, 'duration_minutes': duration, 'teacher_id': teacher_id}
            for day in days]


def save_session_capacities(sb, kind, sessions, values):
    """Ajusta sesiones concretas y conserva los horarios habituales del gimnasio.

    Valida todo antes de escribir. Cada actualización comprueba el cupo anterior
    para no sobreescribir un cambio de otro administrador.
    """
    table = 'block_sessions' if kind == 'open_box' else 'activity_sessions'
    enrollment_table = 'enrollments' if kind == 'open_box' else 'activity_enrollments'
    field = 'block_session_id' if kind == 'open_box' else 'session_id'
    ids = [s['id'] for s in sessions]
    enrolled = sb.table(enrollment_table).select(field).in_(field, ids).eq('status', 'enrolled').execute().data
    counts = {}
    for row in enrolled:
        counts[row[field]] = counts.get(row[field], 0) + 1
    for session in sessions:
        capacity = values[session['id']]
        if not 1 <= capacity <= 100:
            return [], 'Los cupos deben estar entre 1 y 100.'
        if capacity < counts.get(session['id'], 0):
            return [], 'No puedes dejar menos cupos que las personas ya inscritas. No se cambiaron los cupos.'
    saved = []
    for session in sessions:
        capacity = values[session['id']]
        if capacity == session['capacity']:
            continue
        try:
            result = sb.table(table).update({'capacity': capacity}).eq('id', session['id']).eq('capacity', session['capacity']).execute()
            if not result.data:
                return saved, 'Una clase cambió mientras la editabas. Recarga para ver sus cupos actuales.'
        except Exception:
            return saved, 'No se pudo actualizar uno de los bloques. Revisa la conexión y vuelve a intentarlo.'
        saved.append(session['id'])
    return saved, None
