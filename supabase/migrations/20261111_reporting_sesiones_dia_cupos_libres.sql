-- HOME TRAINING · Migración 2026-11-11
-- Vista reporting.sesiones (Data Studio): agrega tres columnas al final.
--   dia                   nombre del día (Lun, Mar, Mié, Jue, Vie, Sáb, Dom)
--   cupos_libres          cupos - inscritos (nunca negativo)
--   inscritos_no_llegaron inscritos - presentes (nunca negativo)
-- Las columnas existentes no cambian. Para ordenar los días en Data Studio
-- se usa dia_semana (1 = lunes ... 7 = domingo).
-- Es segura de ejecutar varias veces (create or replace).

create or replace view reporting.sesiones as
select
  bs.session_date as fecha,
  extract(isodow from bs.session_date)::integer as dia_semana,
  b.name as bloque,
  b.start_time as hora_inicio,
  bs.capacity as cupos,
  (select count(*) from enrollments e
    where e.block_session_id = bs.id and e.status = 'enrolled') as inscritos,
  (select count(*) from attendance a
    where a.block_session_id = bs.id and a.status = 'present') as presentes,
  case
    when exists (select 1 from time_slots t
                  where t.active and t.kind = 'peak'
                    and b.start_time < t.end_time and b.end_time > t.start_time) then 'Peak'
    when exists (select 1 from time_slots t
                  where t.active and t.kind = 'no_peak'
                    and b.start_time < t.end_time and b.end_time > t.start_time) then 'No peak'
    else 'Sin clasificar'
  end as franja,
  case extract(isodow from bs.session_date)::integer
    when 1 then 'Lun' when 2 then 'Mar' when 3 then 'Mié'
    when 4 then 'Jue' when 5 then 'Vie' when 6 then 'Sáb'
    else 'Dom'
  end as dia,
  greatest(
    bs.capacity - (select count(*) from enrollments e
                    where e.block_session_id = bs.id and e.status = 'enrolled'),
    0)::integer as cupos_libres,
  greatest(
    (select count(*) from enrollments e
      where e.block_session_id = bs.id and e.status = 'enrolled')
    - (select count(*) from attendance a
        where a.block_session_id = bs.id and a.status = 'present'),
    0)::integer as inscritos_no_llegaron
from block_sessions bs
join blocks b on b.id = bs.block_id
where bs.status = 'scheduled';
