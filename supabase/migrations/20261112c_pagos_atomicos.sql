-- Ejecutar una vez en Supabase > SQL Editor con rol postgres.
-- Conserva precios, vigencias, sesiones y pagos existentes.
begin;

alter table public.payments add column if not exists request_id uuid;
create unique index if not exists payments_request_id_key on public.payments(request_id) where request_id is not null;

create or replace function public.assign_plan_and_payment(
  p_student_id uuid, p_plan_id uuid, p_starts_on date, p_validity_days int,
  p_amount numeric, p_status text, p_method text default null,
  p_paid_on date default null, p_request_id uuid default null
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare plan public.plans%rowtype; sp public.student_plans%rowtype;
  payment public.payments%rowtype; paid_time timestamptz;
  today_cl date := (now() at time zone 'America/Santiago')::date;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede registrar pagos'; end if;
  if p_request_id is not null then
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_request_id::text,0));
    select * into payment from public.payments where request_id = p_request_id;
    if found then
      select * into sp from public.student_plans where id = payment.student_plan_id;
      if payment.student_id is distinct from p_student_id or sp.plan_id is distinct from p_plan_id
         or sp.starts_on is distinct from p_starts_on or sp.validity_days is distinct from p_validity_days
         or payment.amount is distinct from p_amount then
        raise exception 'Esta operación ya fue guardada con otros datos. Actualiza el listado antes de registrar otra';
      end if;
      return jsonb_build_object('student_plan',to_jsonb(sp),'payment',to_jsonb(payment),'already_saved',true);
    end if;
  end if;
  if not exists(select 1 from public.students where id = p_student_id and active) then
    raise exception 'El alumno ya no está activo. Revisa su ficha';
  end if;
  select * into plan from public.plans where id = p_plan_id and active;
  if not found then raise exception 'El plan ya no está disponible'; end if;
  if p_starts_on is null or p_validity_days is null or p_validity_days < 1 then raise exception 'Revisa el inicio y la vigencia del plan'; end if;
  if p_amount is null or p_amount < 0 or p_amount <> trunc(p_amount) then raise exception 'El monto debe ser un número entero de pesos, mayor o igual a cero'; end if;
  if p_status is null or p_status not in ('paid','pending') then raise exception 'Estado de pago no válido'; end if;
  if p_status = 'paid' then
    if p_method is null or p_method not in ('efectivo','transferencia','debito','credito','otro') then raise exception 'Selecciona la forma de pago'; end if;
    if coalesce(p_paid_on,today_cl) > today_cl then raise exception 'La fecha del pago no puede estar en el futuro'; end if;
    paid_time := case when coalesce(p_paid_on,today_cl) = today_cl then now()
                     else p_paid_on::timestamp at time zone 'America/Santiago' end;
  end if;
  insert into public.student_plans(student_id,plan_id,plan_name,open_box_total,personal_total,recovery_total,validity_days,starts_on,created_by)
    values (p_student_id,plan.id,plan.name,plan.open_box_classes,plan.personal_classes,plan.recovery_sessions,p_validity_days,p_starts_on,auth.uid()) returning * into sp;
  insert into public.payments(student_id,student_plan_id,amount,status,method,paid_at,created_by,request_id)
    values (p_student_id,sp.id,p_amount,p_status,case when p_status='paid' then p_method else null end,paid_time,auth.uid(),p_request_id) returning * into payment;
  return jsonb_build_object('student_plan',to_jsonb(sp),'payment',to_jsonb(payment),'already_saved',false);
end $$;

create or replace function public.settle_payment(
  p_payment_id uuid, p_method text, p_paid_on date default null, p_expected_amount numeric default null
) returns jsonb language plpgsql security invoker set search_path = '' as $$
declare payment public.payments%rowtype; paid_time timestamptz;
  today_cl date := (now() at time zone 'America/Santiago')::date;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede cobrar pagos'; end if;
  select * into payment from public.payments where id=p_payment_id for update;
  if not found then raise exception 'El pago ya no está disponible'; end if;
  if payment.status='void' then raise exception 'Este pago fue anulado. Actualiza el listado'; end if;
  if payment.status='paid' then return jsonb_build_object('payment',to_jsonb(payment),'already_paid',true); end if;
  if p_expected_amount is not null and payment.amount <> p_expected_amount then raise exception 'El monto cambió. Actualiza el cobro antes de confirmar'; end if;
  if p_method is null or p_method not in ('efectivo','transferencia','debito','credito','otro') then raise exception 'Selecciona la forma de pago'; end if;
  if coalesce(p_paid_on,today_cl)>today_cl then raise exception 'La fecha del pago no puede estar en el futuro'; end if;
  paid_time := case when coalesce(p_paid_on,today_cl)=today_cl then now()
                   else p_paid_on::timestamp at time zone 'America/Santiago' end;
  update public.payments set status='paid',method=p_method,paid_at=paid_time where id=p_payment_id returning * into payment;
  return jsonb_build_object('payment',to_jsonb(payment),'already_paid',false);
end $$;

create or replace function public.void_payment(p_payment_id uuid,p_reason text,p_expected_status text default null)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare payment public.payments%rowtype;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede anular pagos'; end if;
  if p_reason is null or length(btrim(p_reason))=0 then raise exception 'Indica el motivo de la anulación'; end if;
  select * into payment from public.payments where id=p_payment_id for update;
  if not found then raise exception 'El pago ya no está disponible'; end if;
  if payment.status='void' then return jsonb_build_object('payment',to_jsonb(payment),'already_void',true); end if;
  if p_expected_status is not null and payment.status <> p_expected_status then raise exception 'El estado del pago cambió. Actualiza el listado antes de anular'; end if;
  update public.payments set status='void',void_reason=btrim(p_reason) where id=p_payment_id returning * into payment;
  return jsonb_build_object('payment',to_jsonb(payment),'already_void',false);
end $$;

create or replace function public.add_personal_classes(p_student_plan_id uuid,p_count int,p_expected_total int default null)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare sp public.student_plans%rowtype; today_cl date := (now() at time zone 'America/Santiago')::date;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede ajustar planes'; end if;
  if p_count is null or p_count < 1 then raise exception 'Indica cuántas clases se agregan'; end if;
  select * into sp from public.student_plans where id=p_student_plan_id for update;
  if not found or sp.status <> 'active' or sp.starts_on>today_cl or sp.expires_on<today_cl then
    raise exception 'El plan ya no está vigente. Revisa la ficha del alumno';
  end if;
  if p_expected_total is not null and sp.personal_total <> p_expected_total then
    raise exception 'El total de clases cambió. Actualiza el plan antes de agregar más';
  end if;
  update public.student_plans set personal_total=personal_total+p_count where id=p_student_plan_id returning * into sp;
  return to_jsonb(sp);
end $$;

revoke all on function public.assign_plan_and_payment(uuid,uuid,date,int,numeric,text,text,date,uuid) from public,anon;
revoke all on function public.settle_payment(uuid,text,date,numeric) from public,anon;
revoke all on function public.void_payment(uuid,text,text) from public,anon;
revoke all on function public.add_personal_classes(uuid,int,int) from public,anon;
grant execute on function public.assign_plan_and_payment(uuid,uuid,date,int,numeric,text,text,date,uuid) to authenticated;
grant execute on function public.settle_payment(uuid,text,date,numeric) to authenticated;
grant execute on function public.void_payment(uuid,text,text) to authenticated;
grant execute on function public.add_personal_classes(uuid,int,int) to authenticated;
commit;
notify pgrst,'reload schema';
