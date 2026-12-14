-- Ejecutar una vez en Supabase > SQL Editor con rol postgres, después de 20261112d_planilla_pagos.sql.
-- Unifica servicios extra y otras actividades: cada servicio (Box, Yoga, Recovery…) es una actividad
-- con horarios, mensaje de WhatsApp, listas y asistencia, y además tiene precio y modo de cobro.
-- No borra ni modifica pagos, participantes ni sesiones existentes.
begin;

alter table public.extra_services add column if not exists activity_id uuid references public.activities(id);
alter table public.extra_services add column if not exists billing_mode text not null default 'per_class';
do $$ begin
  alter table public.extra_services add constraint extra_services_billing_mode_check check (billing_mode in ('monthly','per_class'));
exception when duplicate_object then null; end $$;
create unique index if not exists extra_services_activity_key on public.extra_services(activity_id) where activity_id is not null;

-- Un cobro por clase queda ligado a su inscripción; nunca dos cobros vigentes para la misma inscripción.
alter table public.payments add column if not exists activity_enrollment_id uuid references public.activity_enrollments(id);
create unique index if not exists payments_activity_enrollment_key on public.payments(activity_enrollment_id)
  where activity_enrollment_id is not null and status <> 'void';
create index if not exists payments_service_participant_idx on public.payments(service_participant_id) where service_participant_id is not null;

-- Servicios existentes (por ejemplo Recovery): se crea o reutiliza la actividad con el mismo nombre.
insert into public.activities(name)
select distinct btrim(e.name) from public.extra_services e
 where e.activity_id is null and length(btrim(e.name)) between 2 and 80
   and lower(btrim(e.name)) not in ('openbox','open box','personalizado','personalizados')
on conflict ((lower(btrim(name)))) do nothing;
with pick as (
  select distinct on (lower(btrim(e.name))) e.id, a.id as activity_id
    from public.extra_services e join public.activities a on lower(btrim(a.name)) = lower(btrim(e.name))
   where e.activity_id is null
     and not exists (select 1 from public.extra_services x where x.activity_id = a.id)
   order by lower(btrim(e.name)), e.active desc, e.created_at
)
update public.extra_services e set activity_id = pick.activity_id from pick where e.id = pick.id;

-- Crear o editar un servicio y su actividad en una sola transacción.
create or replace function public.save_extra_service(
  p_activity_id uuid, p_name text, p_price numeric, p_price_external numeric,
  p_billing_mode text, p_active boolean default true
) returns uuid language plpgsql security invoker set search_path = '' as $$
declare act uuid := p_activity_id; nm text := btrim(coalesce(p_name, ''));
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede editar servicios'; end if;
  if length(nm) not between 2 and 80 then raise exception 'Escribe un nombre de entre 2 y 80 caracteres'; end if;
  if lower(nm) in ('openbox','open box','personalizado','personalizados') then
    raise exception 'OpenBox y personalizados ya tienen su propia sección. Elige otro nombre';
  end if;
  if p_price is null or p_price < 0 or p_price <> trunc(p_price) then raise exception 'Revisa el precio para alumnos'; end if;
  if p_price_external is not null and (p_price_external < 0 or p_price_external <> trunc(p_price_external)) then
    raise exception 'Revisa el precio para externos';
  end if;
  if p_billing_mode is null or p_billing_mode not in ('monthly','per_class') then raise exception 'Elige si se cobra mensual o por clase'; end if;
  if exists(select 1 from public.activities a where lower(btrim(a.name)) = lower(nm) and a.id is distinct from act) then
    raise exception 'Ya existe un servicio o actividad con ese nombre';
  end if;
  if act is null then
    insert into public.activities(name, active) values (nm, coalesce(p_active, true)) returning id into act;
  else
    update public.activities set name = nm, active = coalesce(p_active, true) where id = act;
    if not found then raise exception 'El servicio ya no existe. Actualiza la página'; end if;
  end if;
  update public.extra_services set name = nm, price = p_price, price_external = p_price_external,
         billing_mode = p_billing_mode, active = coalesce(p_active, true)
   where activity_id = act;
  if not found then
    insert into public.extra_services(name, price, price_external, billing_mode, active, activity_id)
      values (nm, p_price, p_price_external, p_billing_mode, coalesce(p_active, true), act);
  end if;
  return act;
end $$;

-- Confirma varios cobros de servicios. Todo el lote se guarda o se revierte; un reintento devuelve lo mismo.
-- Entrada por cobro: service_id, amount, expected_amount, method, paid_on, payment_ids (pendiente existente)
--   mensual: month (primer día del mes) y student_id o external_name
--   por clase: enrollment_id (la persona se toma de la inscripción)
create or replace function public.register_service_payment_batch(p_request_id uuid, p_entries jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare item jsonb; previous public.payment_batches%rowtype; svc public.extra_services%rowtype;
  enr record; receipt public.payments%rowtype;
  student uuid; ext text; month date; enrollment uuid; part uuid; pid uuid; ids uuid[];
  v_amount numeric; v_method text; paid_day date; paid_time timestamptz; lock_key text;
  today_cl date := (now() at time zone 'America/Santiago')::date; result jsonb := '[]';
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede registrar pagos'; end if;
  if p_request_id is null or jsonb_typeof(p_entries) is distinct from 'array'
     or jsonb_array_length(p_entries) not between 1 and 100 then
    raise exception 'Selecciona entre 1 y 100 pagos';
  end if;
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_request_id::text, 1));
  select * into previous from public.payment_batches where id = p_request_id;
  if found then
    if previous.payload <> p_entries then raise exception 'Esta confirmación ya se guardó con otros datos. Cierra y actualiza la planilla'; end if;
    return previous.result;
  end if;
  -- Orden estable de bloqueos por servicio: dos administradores no cobran lo mismo a la vez.
  for lock_key in select distinct e->>'service_id' from jsonb_array_elements(p_entries) e order by 1 loop
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended('service:' || lock_key, 5));
  end loop;
  for item in select value from jsonb_array_elements(p_entries) loop
    select * into svc from public.extra_services where id = (item->>'service_id')::uuid and active;
    if not found then raise exception 'El servicio ya no está disponible. Actualiza la planilla'; end if;
    v_amount := (item->>'amount')::numeric; v_method := item->>'method'; paid_day := (item->>'paid_on')::date;
    if v_amount is null or v_amount < 0 or v_amount <> trunc(v_amount) then raise exception 'Revisa los montos'; end if;
    if v_method is null or v_method not in ('efectivo','transferencia','debito','credito','otro') then raise exception 'Selecciona la forma de pago'; end if;
    if paid_day is null or paid_day > today_cl then raise exception 'Revisa la fecha de pago'; end if;
    paid_time := case when paid_day = today_cl then now() else paid_day::timestamp at time zone 'America/Santiago' end;
    month := null; enrollment := null;
    if svc.billing_mode = 'per_class' then
      enrollment := (item->>'enrollment_id')::uuid;
      select x.id, x.student_id, x.external_name, x.status, s.activity_id, s.starts_at into enr
        from public.activity_enrollments x join public.activity_sessions s on s.id = x.session_id
       where x.id = enrollment;
      if not found or enr.activity_id is distinct from svc.activity_id then raise exception 'La inscripción no corresponde a este servicio'; end if;
      student := enr.student_id; ext := enr.external_name;
    else
      month := (item->>'month')::date;
      if month is null or month <> date_trunc('month', month)::date then raise exception 'Mes de cobro no válido'; end if;
      student := nullif(item->>'student_id', '')::uuid; ext := nullif(btrim(item->>'external_name'), '');
      if (student is null) = (ext is null) then raise exception 'Cada cobro necesita un alumno o una persona externa'; end if;
    end if;
    if student is not null and not exists(select 1 from public.students where id = student) then
      raise exception 'Uno de los alumnos ya no existe. Actualiza la planilla';
    end if;
    -- Participante del servicio: se reutiliza el existente o se crea al cobrar.
    select p.id into part from public.service_participants p
     where p.service_id = svc.id and ((student is not null and p.student_id = student)
        or (student is null and p.student_id is null and lower(btrim(p.external_name)) = lower(ext)))
     order by p.active desc, p.created_at limit 1;
    if part is null then
      insert into public.service_participants(service_id, student_id, external_name)
        values (svc.id, student, case when student is null then ext end) returning id into part;
    else
      update public.service_participants set active = true where id = part and not active;
    end if;
    select coalesce(array_agg(value::uuid), '{}') into ids from jsonb_array_elements_text(coalesce(item->'payment_ids', '[]'));
    if cardinality(ids) > 1 then raise exception 'Revisa los pendientes de este cobro por separado'; end if;
    if cardinality(ids) = 1 then
      select * into receipt from public.payments where id = ids[1] for update;
      if not found or receipt.status <> 'pending' or receipt.service_participant_id is distinct from part
         or receipt.amount is distinct from (item->>'expected_amount')::numeric then
        raise exception 'El cobro cambió. Actualiza la planilla';
      end if;
      update public.payments set amount = v_amount, status = 'paid', method = v_method, paid_at = paid_time,
             billing_month = coalesce(month, billing_month), activity_enrollment_id = coalesce(enrollment, activity_enrollment_id)
       where id = receipt.id;
      pid := receipt.id;
    else
      if enrollment is not null then
        if exists(select 1 from public.payments where activity_enrollment_id = enrollment and status <> 'void') then
          raise exception 'Esa clase ya tiene un cobro. Actualiza la planilla';
        end if;
      elsif exists(select 1 from public.payments where service_participant_id = part and billing_month = month
                     and activity_enrollment_id is null and status <> 'void') then
        raise exception 'Ese mes ya tiene un cobro. Actualiza la planilla';
      end if;
      insert into public.payments(student_id, service_participant_id, activity_enrollment_id, billing_month,
                                  amount, status, method, paid_at, created_by)
        values (student, part, enrollment, month, v_amount, 'paid', v_method, paid_time, auth.uid())
        returning id into pid;
    end if;
    result := result || jsonb_build_array(pid);
  end loop;
  insert into public.payment_batches(id, payload, result, created_by) values (p_request_id, p_entries, result, auth.uid());
  return result;
end $$;

revoke all on function public.save_extra_service(uuid, text, numeric, numeric, text, boolean),
  public.register_service_payment_batch(uuid, jsonb) from public, anon;
grant execute on function public.save_extra_service(uuid, text, numeric, numeric, text, boolean),
  public.register_service_payment_batch(uuid, jsonb) to authenticated;

commit;
notify pgrst, 'reload schema';
