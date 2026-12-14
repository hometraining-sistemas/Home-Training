"""Catálogo de planes: validación y guardado (sin interfaz, para poder probarlo)."""
from lib.payments import all_rows, normalized

CATEGORIAS = {'open_box': 'OpenBox', 'personal': 'Personalizado'}
HORARIOS = {None: 'Cualquier horario', 'peak': 'Peak', 'no_peak': 'No peak'}


def cargar_planes(sb):
    return sorted(all_rows(lambda a, b: sb.table('plans').select('*').order('id').range(a, b)),
                  key=lambda p: (not p.get('active'), p.get('category') or '', p.get('months') or 1, int(p.get('price') or 0), p['name']))


def alumnos_por_plan(sb):
    """{plan_id: cantidad de planes de alumnos creados con ese plan} (incluye planes antiguos)."""
    counts = {}
    for row in all_rows(lambda a, b: sb.table('student_plans').select('id,plan_id').order('id').range(a, b)):
        if row.get('plan_id'):
            counts[row['plan_id']] = counts.get(row['plan_id'], 0) + 1
    return counts


def validar(datos, planes, plan_id=None):
    """Devuelve (registro listo para guardar, error). datos viene del formulario."""
    nombre = ' '.join((datos.get('name') or '').split())
    if not 2 <= len(nombre) <= 80:
        return None, 'Escribe un nombre de entre 2 y 80 caracteres.'
    if any(normalized(p['name']) == normalized(nombre) and p['id'] != plan_id for p in planes):
        return None, 'Ya existe un plan con ese nombre. Usa otro nombre o edita el existente.'
    categoria = datos.get('category')
    if categoria not in CATEGORIAS:
        return None, 'Elige el tipo de plan.'
    numeros = {}
    for campo, etiqueta, minimo in (('price', 'el precio', 0), ('validity_days', 'los días de vigencia', 1), ('months', 'los meses', 1),
                                    ('personal_classes', 'las clases personalizadas', 0), ('recovery_sessions', 'las sesiones de Recovery', 0)):
        valor = datos.get(campo)
        if valor is None or int(valor) != valor or valor < minimo:
            return None, f'Revisa {etiqueta}.'
        numeros[campo] = int(valor)
    ilimitado = bool(datos.get('unlimited'))
    clases = None if ilimitado else datos.get('open_box_classes')
    if not ilimitado and (clases is None or int(clases) != clases or clases < 0):
        return None, 'Revisa las clases OpenBox.'
    if categoria == 'open_box' and not ilimitado and not clases:
        return None, 'Un plan OpenBox debe tener al menos 1 clase o ser ilimitado.'
    if categoria == 'personal' and not numeros['personal_classes']:
        return None, 'Un plan personalizado debe tener al menos 1 clase personalizada.'
    opcional = lambda v: int(v) if v else None
    registro = dict(name=nombre, category=categoria, open_box_classes=None if clases is None else int(clases),
                    max_age=opcional(datos.get('max_age')), weekly_limit=opcional(datos.get('weekly_limit')),
                    allowed_blocks=sorted(datos.get('allowed_blocks') or []) or None,
                    group_size=datos.get('group_size') if categoria == 'personal' else None,
                    time_slot=datos.get('time_slot') if categoria == 'personal' else None,
                    notes=(datos.get('notes') or '').strip() or None, active=bool(datos.get('active', True)), **numeros)
    return registro, None


def guardar(sb, registro, plan_id=None):
    if plan_id:
        return sb.table('plans').update(registro).eq('id', plan_id).execute().data
    return sb.table('plans').insert(registro).execute().data


def resumen(plan):
    """Texto corto con lo que incluye el plan."""
    partes = []
    if plan.get('category') == 'personal' or plan.get('personal_classes'):
        partes.append(f"{plan.get('personal_classes') or 0} personalizadas")
    clases = plan.get('open_box_classes')
    if clases is None:
        partes.append('OpenBox ilimitado')
    elif clases:
        partes.append(f'{clases} clases OpenBox')
    if plan.get('recovery_sessions'):
        partes.append(f"{plan['recovery_sessions']} Recovery")
    partes.append(f"vigencia {plan.get('validity_days') or 30} días")
    if plan.get('max_age'):
        partes.append(f"hasta {plan['max_age']} años")
    if plan.get('weekly_limit'):
        partes.append(f"máx. {plan['weekly_limit']} por semana")
    if plan.get('allowed_blocks'):
        partes.append('bloques ' + ', '.join(plan['allowed_blocks']))
    if plan.get('group_size') == 2:
        partes.append('pareja')
    if plan.get('time_slot'):
        partes.append(HORARIOS[plan['time_slot']].lower())
    return ' · '.join(partes)
