-- HOME TRAINING · Vistas para los indicadores 1, 4 y 16 (servicios extra) en Data Studio
-- Solo crea vistas de lectura en el esquema reporting. No modifica ni borra datos.
-- Usa códigos anónimos (sin nombres de alumnos).

-- Indicador 1 · Alumnos activos
create or replace view reporting.alumnos as
select md5(s.id::text) as alumno_codigo,
       s.active as activo,
       v.vigente as con_plan_vigente,
       case when not s.active then 'Inactivo'
            when v.vigente then 'Activo con plan vigente'
            else 'Activo sin plan vigente' end as situacion
from public.students s
cross join lateral (
  select exists (select 1 from public.student_plans sp
                 where sp.student_id = s.id and sp.status = 'active'
                   and sp.expires_on >= current_date) as vigente
) v;

-- Indicador 4 · Tasa de renovación (una fila por plan vencido)
-- Renovado = el mismo alumno inicia otro plan del mismo tipo a más tardar 7 días después del vencimiento.
-- Solo entran planes cuyo plazo de 7 días ya terminó. Se excluyen los planes anulados.
-- Tasa = promedio de la columna "renovado".
create or replace view reporting.renovaciones as
select md5(sp.student_id::text) as alumno_codigo,
       sp.plan_name as plan,
       case when coalesce(sp.personal_total, 0) > 0 then 'Personalizado' else 'Open Box' end as tipo_plan,
       sp.expires_on as vencimiento,
       to_char(sp.expires_on, 'YYYY-MM') as mes,
       case when r.ok then 1 else 0 end as renovado,
       case when r.ok then 'Renovó' else 'No renovó' end as resultado
from public.student_plans sp
cross join lateral (
  select exists (select 1 from public.student_plans n
                 where n.student_id = sp.student_id
                   and n.id <> sp.id
                   and n.status <> 'cancelled'
                   and (coalesce(n.personal_total, 0) > 0) = (coalesce(sp.personal_total, 0) > 0)
                   and n.starts_on > sp.starts_on
                   and n.starts_on <= sp.expires_on + 7) as ok
) r
where sp.status <> 'cancelled'
  and sp.expires_on + 7 < current_date;

-- Indicador 16 · Ingresos por servicio extra (una fila por pago no anulado)
create or replace view reporting.servicios_extra as
select f.fecha,
       to_char(f.fecha, 'YYYY-MM') as mes,
       es.name as servicio,
       pg.status as estado,
       case when pg.status = 'paid' then pg.amount else 0 end as monto_pagado,
       case when pg.status = 'pending' then pg.amount else 0 end as monto_por_cobrar
from public.payments pg
join public.service_participants p on p.id = pg.service_participant_id
join public.extra_services es on es.id = p.service_id
cross join lateral (
  select (coalesce(pg.paid_at, pg.created_at) at time zone 'America/Santiago')::date as fecha
) f
where pg.status <> 'void';

grant usage on schema reporting to datastudio;
grant select on reporting.alumnos, reporting.renovaciones, reporting.servicios_extra to datastudio;
