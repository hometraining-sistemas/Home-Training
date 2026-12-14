"""Calendario que solo deja elegir los días con clases; el resto se muestra en gris."""
from datetime import date, timedelta
from pathlib import Path

from streamlit.components.v2 import component

from lib.utils import hhmm

ASSETS = Path(__file__).parent / 'class_calendar_assets'
calendar_component = component('home_training_class_calendar', html='<div id="calendar"></div>',
    css=(ASSETS / 'calendar.css').read_text(encoding='utf-8'), js=(ASSETS / 'calendar.js').read_text(encoding='utf-8'))


def openbox_days(blocks, first_day, days=120):
    """[(fecha, ['08:00', …])] de los próximos días con bloques OpenBox activos."""
    result = []
    for offset in range(days):
        day = first_day + timedelta(days=offset)
        hours = sorted(hhmm(b['start_time']) for b in blocks if b.get('active', True) and day.isoweekday() in b['weekdays'])
        if hours:
            result.append((day, hours))
    return result


def resolve_day(value, days, default):
    """Acepta solo un día habilitado; cualquier otro valor vuelve al día por defecto."""
    allowed = {d for d, _ in days}
    try:
        chosen = date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        chosen = None
    return chosen if chosen in allowed else default


def class_day_picker(container, label, days, key, default, today, last_day=None):
    """days: [(fecha, ['19:00', …])] ya ordenados. Devuelve la fecha elegida."""
    last_day = max(last_day or today + timedelta(days=120), days[-1][0])
    data = dict(label=label, key=key, today=str(today), selected=str(default), last_day=str(last_day),
                days=[dict(iso=str(d), hours=hours) for d, hours in days])
    with container:
        result = calendar_component(key=key, data=data, default={'date': str(default)}, on_date_change=lambda: None)
    return resolve_day(getattr(result, 'date', None), days, default)
