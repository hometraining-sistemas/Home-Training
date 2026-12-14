-- Dashboard página 5 (Finanzas): columnas calculadas en reporting.pagos.
-- Idempotente: create or replace view; las columnas existentes se mantienen en el mismo orden.

create or replace view reporting.pagos as
select (coalesce(pg.paid_at, pg.created_at) at time zone 'America/Santiago')::date as fecha,
       pg.amount as monto,
       pg.status as estado,
       pg.method as metodo,
       sp.plan_name as plan,
       case when pg.service_participant_id is not null then 'servicio extra' else 'plan' end as origen,
       to_char((coalesce(pg.paid_at, pg.created_at) at time zone 'America/Santiago')::date, 'YYYY-MM') as mes,
       case when pg.status = 'paid' then pg.amount else 0 end as monto_pagado,
       case when pg.status = 'pending' then pg.amount else 0 end as monto_por_cobrar,
       coalesce(sp.plan_name, 'Servicio extra') as concepto
from payments pg
left join student_plans sp on sp.id = pg.student_plan_id;
