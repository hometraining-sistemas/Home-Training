"""Resumen del día: bloques OpenBox, clases personalizadas y servicios extra con sus inscritos."""
from html import escape

from lib.payments import all_rows, normalized
from lib.ui import tone_ocupacion

TIPOS_EXTRA = ('activity', 'service')


def _h(value):
    return escape(str(value if value is not None else ''))


def inscritos_por_bloque(sb, session_ids):
    """{session_id: [nombres]} de las reservas OpenBox vigentes, ordenados por nombre."""
    out = {sid: [] for sid in session_ids}
    ids = list(session_ids)
    for start in range(0, len(ids), 150):
        chunk = ids[start:start + 150]
        for e in all_rows(lambda a, b: sb.table('enrollments').select('id,block_session_id,students(full_name,nickname)')
                          .in_('block_session_id', chunk).eq('status', 'enrolled').order('id').range(a, b)):
            alumno = e.get('students') or {}
            out.setdefault(e['block_session_id'], []).append(alumno.get('full_name') or alumno.get('nickname') or 'Sin nombre')
    return {sid: sorted(nombres, key=normalized) for sid, nombres in out.items()}


def _lista(nombres, vacio):
    if not nombres:
        return f'<div class="ht-det-empty">{_h(vacio)}</div>'
    filas = ''.join(f'<li><span class="ht-det-n">{i}</span>{_h(n)}</li>' for i, n in enumerate(nombres, 1))
    return f'<ol class="ht-det-list">{filas}</ol>'


def bloque_desplegable(letra, titulo, detalle, nombres, cupos):
    """Fila de bloque que se abre para ver a los inscritos y el total."""
    total = len(nombres)
    tono = tone_ocupacion(total, cupos)
    pct = min(100, round(100 * total / cupos)) if cupos else 0
    resumen = (f'<summary class="ht-row"><div class="ht-letter">{_h(letra)}</div>'
               f'<div class="ht-info"><div class="a">{_h(titulo)}</div><div class="b">{_h(detalle)}</div></div>'
               f'<div class="ht-bar {tono}"><i style="width:{pct}%"></i></div>'
               f'<div class="ht-count {tono}">{total}/{cupos}</div><span class="ht-chev" aria-hidden="true"></span></summary>')
    pie = f'<div class="ht-det-total">Total: {total} inscrito{"s" if total != 1 else ""} de {cupos} cupos</div>'
    return f'<details class="ht-det">{resumen}<div class="ht-det-body">{_lista(nombres, "Todavía no hay inscritos.")}{pie}</div></details>'


def clase_desplegable(hora, titulo, profesor, nombres, etiqueta='participante'):
    total = len(nombres)
    plural = etiqueta + ('s' if total != 1 else '')
    resumen = (f'<summary class="ht-row"><div class="ht-hour">{_h(hora)}</div>'
               f'<div class="ht-info"><div class="a">{_h(titulo)}</div><div class="b">Prof. {_h(profesor)}</div></div>'
               f'<div class="ht-count">{total}</div><span class="ht-chev" aria-hidden="true"></span></summary>')
    pie = f'<div class="ht-det-total">Total: {total} {plural}</div>'
    return f'<details class="ht-det">{resumen}<div class="ht-det-body">{_lista(nombres, "Sin inscritos.")}{pie}</div></details>'


def clases_del_dia(sb, dia, profesores):
    """(personalizadas, servicios) del día, cada una con hora, título, profesor y nombres de inscritos."""
    from lib.staff_attendance import classes_on, roster
    personales, extras = [], []
    for clase in classes_on(sb, dia):
        if clase['kind'] == 'open_box':
            continue
        nombres = [p['name'] for p in roster(sb, clase)]
        item = dict(hora=clase['hour'], titulo=clase['title'], nombres=nombres,
                    profesor=profesores.get(clase.get('teacher_id')) or 'Sin asignar')
        (personales if clase['kind'] == 'personal' else extras).append(item)
    return personales, extras


CSS = """
<style>
.ht-det { border-top: 1px solid var(--line); }
.ht-det:first-of-type { border-top: 0; }
.ht-det > summary { list-style: none; cursor: pointer; border-top: 0 !important; border-radius: 10px; }
.ht-det > summary::-webkit-details-marker { display: none; }
.ht-det > summary:hover .a { color: var(--lime-text); }
.ht-det > summary:focus-visible { outline: 2px solid var(--lime-strong); outline-offset: 2px; }
.ht-chev { width: 8px; height: 8px; border-right: 2px solid var(--muted); border-bottom: 2px solid var(--muted); transform: rotate(45deg); flex: none; margin: 0 4px 4px 2px; transition: transform .15s; }
.ht-det[open] .ht-chev { transform: rotate(-135deg); margin-bottom: 0; margin-top: 4px; }
.ht-det-body { padding: 0 0 14px 52px; }
.ht-det-list { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 4px 16px; }
.ht-det-list li { font-size: 13px; color: var(--text); padding: 3px 0; display: flex; gap: 8px; margin: 0; }
.ht-det-n { color: var(--muted); min-width: 18px; text-align: right; }
.ht-det-total { font-size: 12px; font-weight: 600; color: var(--lime-text); margin-top: 8px; }
.ht-det-empty { font-size: 13px; color: var(--muted); }
.ht-hour { min-width: 52px; font-size: 15px; font-weight: 700; color: var(--text); }
.ht-cards2 { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 16px; margin-top: 16px; }
@media (max-width: 900px) { .ht-cards2 { grid-template-columns: minmax(0, 1fr); } }
@media (max-width: 640px) { .ht-det-body { padding-left: 0; } }
</style>
"""
