"""Advertencias de inscripción que no bloquean reservas legítimas."""
from collections import defaultdict


def multiple_blocks(existing, proposed):
    """Detecta una persona en varias sesiones OpenBox del mismo día.

    Compara las selecciones revisadas con la base de datos y con el resto del
    texto, incluyendo reservas que ya existían en un pegado anterior.
    """
    assignments = defaultdict(dict)
    touched = {}
    for item in existing:
        if item.get('status', 'enrolled') == 'enrolled':
            assignments[(item['day'], item['identity'])][item['session_id']] = item['block']
    for item in proposed:
        key = (item['day'], item['identity'])
        assignments[key][item['session_id']] = item['block']
        touched[key] = item['name']
    return [dict(day=day, identity=identity, name=name, blocks=list(assignments[(day, identity)].values()))
            for (day, identity), name in touched.items() if len(assignments[(day, identity)]) > 1]
