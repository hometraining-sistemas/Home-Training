"""Reservas de OpenBox que todavía se pueden reagendar."""
from datetime import timedelta

from lib.payments import all_rows


def reservas_reagendables(sb, hoy, alumno_id=None, dias=1, dias_faltas=30):
    """Lista de (reserva, clase, faltó), ordenada por fecha y hora.

    Con alumno trae todas sus próximas reservas y sus faltas recientes; sin alumno, solo hoy y los días siguientes indicados.
    Se omiten las clases a las que asistió. De las fechas pasadas solo se incluyen las marcadas como «No asistió».
    """
    desde = hoy - timedelta(days=dias_faltas) if alumno_id else hoy

    def consulta_clases(a, b):
        q = sb.table('block_sessions') \
            .select('id,session_date,blocks(name,start_time,end_time)') \
            .eq('status', 'scheduled').gte('session_date', str(desde))
        if not alumno_id:
            q = q.lte('session_date', str(hoy + timedelta(days=dias)))
        return q.order('id').range(a, b)

    clases = {c['id']: c for c in all_rows(consulta_clases)}
    ids = list(clases)
    reservas, estados = [], {}
    for i in range(0, len(ids), 100):
        lote = ids[i:i + 100]

        def consulta_reservas(a, b):
            q = sb.table('enrollments').select('id,block_session_id,student_id,students(full_name,nickname)') \
                .in_('block_session_id', lote).eq('status', 'enrolled')
            if alumno_id:
                q = q.eq('student_id', alumno_id)
            return q.order('id').range(a, b)

        def consulta_asistencia(a, b):
            q = sb.table('attendance').select('id,block_session_id,student_id,status').in_('block_session_id', lote)
            if alumno_id:
                q = q.eq('student_id', alumno_id)
            return q.order('id').range(a, b)

        reservas += all_rows(consulta_reservas)
        estados.update({(x['block_session_id'], x['student_id']): x['status'] for x in all_rows(consulta_asistencia)})

    resultado = []
    for r in reservas:
        clase, estado = clases[r['block_session_id']], estados.get((r['block_session_id'], r['student_id']))
        if estado == 'absent' or (estado is None and clase['session_date'] >= str(hoy)):
            resultado.append((r, clase, estado == 'absent'))
    return sorted(resultado, key=lambda x: (x[1]['session_date'], str(x[1]['blocks']['start_time']), x[0]['students']['full_name']))
