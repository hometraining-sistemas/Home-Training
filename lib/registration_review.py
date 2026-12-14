"""Clasificación de las filas revisadas antes de dibujar sus controles."""
from lib.registration_checks import multiple_blocks
from lib.whatsapp import norm

SKIP, NEW, EXTERNAL = '__skip__', '__new__', '__external__'


def classify_rows(rows, existing_openbox, students):
    seen, proposed, payload = set(), [], []
    counters = dict(pending=0, already=0, cancelled=0, repeated=0, omitted=0)
    for row in rows:
        selected, session = row['selected'], row['session']
        row['conflict'] = None
        if row.get('omitted') or selected == SKIP:
            row['state'] = 'omitted'
            counters['omitted'] += 1
            continue
        if selected is None or session is None:
            row['state'] = 'pending'
            counters['pending'] += 1
            continue
        student_id = None if selected in (NEW, EXTERNAL) else selected
        identity = student_id or ('new:' if selected == NEW else 'external:') + norm(row['name'])
        row['identity'] = identity
        row['person_name'] = students[student_id]['full_name'] if student_id else row['name']
        key = (session['id'], identity)
        existing = row['existing'].get(key)
        if row['kind'] == 'open_box' and existing != 'cancelled':
            proposed.append(dict(day=row['day'], identity=identity, session_id=session['id'],
                                 block=row['block_label'], name=row['person_name']))
        if existing == 'cancelled':
            row['state'] = 'cancelled'
            counters['cancelled'] += 1
        elif existing == 'enrolled':
            row['state'] = 'already'
            counters['already'] += 1
        elif key in seen:
            row['state'] = 'repeated'
            counters['repeated'] += 1
        else:
            seen.add(key)
            row['state'] = 'ready'
            payload.append(dict(kind=row['kind'], session_id=session['id'], student_id=student_id, name=row['name']))
    conflicts = multiple_blocks(existing_openbox, proposed)
    by_person = {(c['day'], c['identity']): c for c in conflicts}
    for row in rows:
        if row['kind'] == 'open_box' and row['state'] not in ('pending', 'omitted', 'cancelled'):
            row['conflict'] = by_person.get((row['day'], row.get('identity')))
    return payload, counters, conflicts


def review_priority(row):
    return 0 if row['state'] == 'pending' else (1 if row.get('conflict') else 2)
