"""Horarios semanales y clases concretas por fecha."""
from datetime import datetime, time

from lib.utils import TZ, hhmm


def reschedule_options(sb, day, source_session_id, student_id, now=None):
    now = now or datetime.now(TZ)
    blocks = sb.table('blocks').select('*').eq('active', True).order('start_time').execute().data
    blocks = [b for b in blocks if day.isoweekday() in b['weekdays']]
    sessions = sb.table('block_sessions').select('id,block_id,capacity,status').eq('session_date', str(day)).execute().data
    by_block = {s['block_id']: s for s in sessions}
    ids = [s['id'] for s in sessions]
    enrolled = sb.table('enrollments').select('block_session_id,student_id').in_('block_session_id', ids).eq('status', 'enrolled').execute().data if ids else []
    occupied, own = {}, set()
    for row in enrolled:
        sid = row['block_session_id']
        occupied[sid] = occupied.get(sid, 0) + 1
        if row['student_id'] == student_id:
            own.add(sid)
    result = []
    reasons = {'active': len(blocks), 'full': 0, 'cancelled': 0, 'current': 0, 'past': 0, 'already': 0}
    for block in blocks:
        session = by_block.get(block['id'])
        if datetime.combine(day, time.fromisoformat(str(block['start_time'])), TZ) <= now:
            reasons['past'] += 1
            continue
        if session and session['id'] == source_session_id:
            reasons['current'] += 1
            continue
        if session and session['status'] != 'scheduled':
            reasons['cancelled'] += 1
            continue
        if session and session['id'] in own:
            reasons['already'] += 1
            continue
        capacity = session['capacity'] if session else block['capacity']
        free = capacity - occupied.get(session['id'], 0) if session else capacity
        if free <= 0:
            reasons['full'] += 1
            continue
        result.append({**block, 'session_id': session['id'] if session else None, 'free': free, 'capacity': capacity})
    return result, reasons


def destination_label(block):
    return f"Bloque {block['name']} · {hhmm(block['start_time'])}–{hhmm(block['end_time'])} · {block['free']} cupos libres"
