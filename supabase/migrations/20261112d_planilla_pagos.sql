-- Ejecutar completo en SQL Editor con rol postgres, después de 20261112c.
begin;
alter table public.payments add column if not exists billing_month date;
create table if not exists public.student_billing (
 student_id uuid primary key references public.students(id) on delete cascade,
 plan_id uuid not null references public.plans(id),
 amount numeric(12,0) not null check(amount>=0),
 updated_at timestamptz not null default now()
);
-- Usa el último plan asignado y su importe real como acuerdo inicial.
insert into public.student_billing(student_id,plan_id,amount)
select distinct on(sp.student_id) sp.student_id,sp.plan_id,coalesce(pay.amount,p.price)
from public.student_plans sp join public.plans p on p.id=sp.plan_id
left join lateral(select amount from public.payments where student_plan_id=sp.id and status<>'void' order by created_at desc,id limit 1) pay on true
where sp.status<>'cancelled' order by sp.student_id,sp.starts_on desc,sp.created_at desc
on conflict(student_id) do nothing;
create table if not exists public.payment_batches (
 id uuid primary key, payload jsonb not null, result jsonb not null,
 created_by uuid not null references public.profiles(id), created_at timestamptz not null default now()
);
alter table public.student_billing enable row level security;
alter table public.payment_batches enable row level security;
create policy billing_admin on public.student_billing for all to authenticated using(private.is_admin()) with check(private.is_admin());
create policy batches_admin on public.payment_batches for all to authenticated using(private.is_admin()) with check(private.is_admin());
grant select,insert,update on public.student_billing to authenticated;
grant select,insert on public.payment_batches to authenticated;
create or replace function public.save_student_billing(p_student_id uuid,p_plan_id uuid,p_amount numeric)
returns void language plpgsql security invoker set search_path='' as $$
begin
 if not private.is_admin() then raise exception 'Solo el administrador puede editar el plan acordado'; end if;
 if not exists(select 1 from public.plans where id=p_plan_id and active) then raise exception 'Selecciona un plan activo'; end if;
 if p_amount is null or p_amount<0 or p_amount<>trunc(p_amount) then raise exception 'Revisa el monto en pesos'; end if;
 insert into public.student_billing(student_id,plan_id,amount) values(p_student_id,p_plan_id,p_amount)
 on conflict(student_id) do update set plan_id=excluded.plan_id,amount=excluded.amount,updated_at=now();
end $$;
create or replace function public.register_payment_batch(p_request_id uuid,p_entries jsonb)
returns jsonb language plpgsql security invoker set search_path='' as $$
declare item jsonb; receipt public.payments%rowtype; previous public.payment_batches%rowtype;
 student uuid; month date; starts date; paid_day date; plan uuid; amount numeric; method text;
 result jsonb:='[]'; ids uuid[]; found_ids uuid[]; pid uuid; created jsonb;
begin
 if not private.is_admin() then raise exception 'Solo el administrador puede registrar pagos'; end if;
 if p_request_id is null or jsonb_typeof(p_entries)<>'array' or jsonb_array_length(p_entries) not between 1 and 100 then raise exception 'Selecciona entre 1 y 100 pagos'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_request_id::text,1));
 select * into previous from public.payment_batches where id=p_request_id;
 if found then
  if previous.payload<>p_entries then raise exception 'Esta confirmación ya se guardó con otros datos. Cierra y actualiza la planilla'; end if;
  return previous.result;
 end if;
 -- Orden estable: dos administradores no pueden renovar el mismo alumno simultáneamente.
 for student in select distinct (e->>'student_id')::uuid from jsonb_array_elements(p_entries) e order by 1 loop
  perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(student::text,2));
 end loop;
 for item in select value from jsonb_array_elements(p_entries) loop
  student:=(item->>'student_id')::uuid; month:=(item->>'month')::date;
  if month is null or month<>date_trunc('month',month)::date then raise exception 'Mes de cobro no válido'; end if;
  if not exists(select 1 from public.students where id=student and active) then raise exception 'Un alumno ya no está activo. Actualiza la planilla'; end if;
  amount:=(item->>'amount')::numeric; method:=item->>'method'; paid_day:=(item->>'paid_on')::date;
  if amount is null or amount<0 or amount<>trunc(amount) then raise exception 'Revisa los montos'; end if;
  if paid_day is null or paid_day>(now() at time zone 'America/Santiago')::date then raise exception 'Revisa la fecha de pago'; end if;
  if method is null or method not in ('efectivo','transferencia','debito','credito','otro') then raise exception 'Selecciona la forma de pago'; end if;
  select coalesce(array_agg(value::uuid),'{}') into ids from jsonb_array_elements_text(coalesce(item->'payment_ids','[]'));
  select coalesce(array_agg(p.id order by p.id),'{}') into found_ids
   from public.payments p left join public.student_plans sp on sp.id=p.student_plan_id
   where p.student_id=student and p.student_plan_id is not null and p.service_participant_id is null and p.status='pending'
   and date_trunc('month',coalesce(p.billing_month,sp.starts_on,(p.created_at at time zone 'America/Santiago')::date))::date=month;
  if (select coalesce(array_agg(x order by x),'{}') from unnest(ids) x)<>found_ids then raise exception 'Los pendientes cambiaron. Actualiza la planilla antes de confirmar'; end if;
  if cardinality(ids)>0 then
   -- Cada pendiente se revisa por separado, evitando repartir importes implícitamente.
   if cardinality(ids)<>1 then raise exception 'Revisa los pendientes de este mes por separado'; end if;
   select * into receipt from public.payments where id=ids[1] for update;
   if receipt.status<>'pending' or receipt.amount is distinct from (item->>'expected_amount')::numeric then raise exception 'El cobro cambió. Actualiza la planilla'; end if;
   update public.payments p set amount=(item->>'amount')::numeric,billing_month=month where p.id=receipt.id;
   perform public.settle_payment(receipt.id,method,paid_day,(item->>'amount')::numeric);
   pid:=receipt.id;
  else
   if exists(select 1 from public.payments p join public.student_plans sp on sp.id=p.student_plan_id where p.student_id=student and p.status='paid' and p.service_participant_id is null
    and date_trunc('month',coalesce(p.billing_month,sp.starts_on))::date=month) then raise exception 'Ese mes ya tiene un pago. Actualiza la planilla'; end if;
   plan:=(item->>'plan_id')::uuid; starts:=(item->>'starts_on')::date;
   if starts is null or date_trunc('month',starts)::date<>month then raise exception 'El inicio del plan debe corresponder al mes seleccionado'; end if;
   if exists(select 1 from public.student_plans sp where sp.student_id=student and sp.status<>'cancelled' and sp.starts_on<=starts and sp.expires_on>=starts) then raise exception 'El inicio se superpone con otro plan. Revisa su fecha'; end if;
   if not exists(select 1 from public.student_billing b where b.student_id=student and b.plan_id=plan and b.amount=(item->>'expected_amount')::numeric) then raise exception 'El plan acordado cambió. Abre el nombre del alumno y revisa su plan'; end if;
   created:=public.assign_plan_and_payment(student,plan,starts,(select validity_days from public.plans where id=plan),amount,'paid',method,paid_day,gen_random_uuid());
   pid:=(created->'payment'->>'id')::uuid;
   update public.payments set billing_month=month where id=pid;
  end if;
  result:=result||jsonb_build_array(pid);
 end loop;
 insert into public.payment_batches(id,payload,result,created_by) values(p_request_id,p_entries,result,auth.uid());
 return result;
end $$;
revoke all on function public.save_student_billing(uuid,uuid,numeric),public.register_payment_batch(uuid,jsonb) from public,anon;
grant execute on function public.save_student_billing(uuid,uuid,numeric),public.register_payment_batch(uuid,jsonb) to authenticated;
commit;
notify pgrst,'reload schema';
