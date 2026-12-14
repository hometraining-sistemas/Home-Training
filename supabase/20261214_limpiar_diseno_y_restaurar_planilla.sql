-- 14-12-2026 · Borra los datos de diseño/prueba y restaura los datos de la planilla
-- "Excel home 2026 - actualizado" (carga original del 12-11-2026, migración carga_datos_reales_excel).
-- Los datos de la planilla se toman del registro de cambios (audit_log), tal como se insertaron ese día.
-- No toca: catálogo de planes, bloques, horarios, sesiones de bloque, servicios, actividades, perfiles ni cuentas.

-- 1. Borrar datos de alumnos y movimientos (todo lo que no viene de la planilla)
delete from public.payments;
delete from public.activity_attendance;
delete from public.activity_enrollments;
delete from public.activity_sessions;
delete from public.teacher_presence;
delete from public.class_checkins;
delete from public.attendance;
delete from public.enrollments;
delete from public.whatsapp_lists;
delete from public.personal_session_students;
delete from public.personal_sessions;
delete from public.service_attendance;
delete from public.payment_batches;
delete from public.service_participants;
delete from public.service_sessions;
delete from public.student_billing;
delete from public.student_contacts;
delete from public.student_plans;
delete from public.students;

-- 2. Restaurar alumnos, planes y pagos de la planilla
with src as (
  select new_data from public.audit_log
  where table_name = 'students' and action = 'INSERT' and user_id is null
    and (at at time zone 'America/Santiago')::date = date '2026-11-12'
)
insert into public.students (id, full_name, nickname, active, incomplete, created_via, created_by, created_at)
select r.id, r.full_name, r.nickname, r.active, r.incomplete, r.created_via, r.created_by, r.created_at
from src, jsonb_populate_record(null::public.students, src.new_data) r;

with src as (
  select new_data from public.audit_log
  where table_name = 'student_plans' and action = 'INSERT' and user_id is null
    and (at at time zone 'America/Santiago')::date = date '2026-11-12'
)
insert into public.student_plans (id, student_id, plan_id, plan_name, open_box_total, personal_total, open_box_used, personal_used,
                                  validity_days, starts_on, expires_on, status, created_by, created_at, recovery_total, recovery_used)
select r.id, r.student_id, r.plan_id, r.plan_name, r.open_box_total, r.personal_total, 0, 0,
       r.validity_days, r.starts_on, r.expires_on,
       case when r.expires_on >= current_date then 'active' else 'exhausted' end,
       r.created_by, r.created_at, coalesce(r.recovery_total, 0), 0
from src, jsonb_populate_record(null::public.student_plans, src.new_data) r;

with src as (
  select new_data from public.audit_log
  where table_name = 'payments' and action = 'INSERT' and user_id is null
    and (at at time zone 'America/Santiago')::date = date '2026-11-12'
)
insert into public.payments (id, student_id, student_plan_id, amount, method, status, paid_at, created_by, created_at)
select r.id, r.student_id, r.student_plan_id, r.amount, r.method, r.status, r.paid_at, r.created_by, r.created_at
from src, jsonb_populate_record(null::public.payments, src.new_data) r;
