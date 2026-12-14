-- Ejecutar una vez en Supabase SQL Editor como postgres.
-- Disponibilidad efectiva de horarios y reagendamiento atómico de OpenBox.
begin;

create function private.enrollment_availability() returns trigger
language plpgsql security definer set search_path = '' as $$
declare available boolean; state text; cap int; used int;
begin
  if new.status <> 'enrolled' then return new; end if;
  if tg_op = 'UPDATE' then
    if old.status = 'enrolled' and old.block_session_id = new.block_session_id then return new; end if;
  end if;
  select b.active, s.status, s.capacity into available, state, cap
    from public.block_sessions s join public.blocks b on b.id = s.block_id
    where s.id = new.block_session_id for update of s;
  if not found or not available or state <> 'scheduled' then
    raise exception 'El bloque está inactivo o la clase fue cancelada';
  end if;
  select count(*) into used from public.enrollments
    where block_session_id = new.block_session_id and status = 'enrolled' and id <> new.id;
  if used >= cap then raise exception 'El bloque no tiene cupos disponibles'; end if;
  return new;
end $$;
revoke all on function private.enrollment_availability() from public, anon, authenticated;
-- Corre antes del trigger de planes: primero se bloquea la clase, luego se reserva.
create trigger aaa_enrollment_availability before insert or update of status, block_session_id on public.enrollments
  for each row execute function private.enrollment_availability();

-- Corrige la combinación de fecha + hora del plazo de cancelación.
create or replace function private.enrollment_before_update() returns trigger
language plpgsql security definer set search_path = '' as $$
declare dl timestamptz; d date; pid uuid;
begin
  if old.status = 'enrolled' and new.status = 'cancelled' then
    new.cancelled_at := now();
    if new.student_plan_id is not null then
      select ((s.session_date - b.cancel_days_before) + b.cancel_until) at time zone 'America/Santiago'
        into dl
        from public.block_sessions s join public.blocks b on b.id = s.block_id
       where s.id = new.block_session_id;
      if now() <= dl then
        update public.student_plans
           set open_box_used = greatest(open_box_used - 1, 0),
               status = case when status = 'exhausted' then 'active' else status end
         where id = new.student_plan_id;
        new.refunded := true;
      end if;
    end if;
  elsif old.status = 'cancelled' and new.status = 'enrolled' then
    select session_date into d from public.block_sessions where id = new.block_session_id;
    pid := private.pick_plan(new.student_id, d);
    new.student_plan_id := pid;
    new.cancelled_at := null;
    new.refunded := false;
    if pid is not null then
      update public.student_plans set open_box_used = open_box_used + 1 where id = pid;
    end if;
  end if;
  return new;
end $$;

create function public.reschedule_enrollment(p_enrollment_id uuid, p_block_id uuid, p_date date)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare old_enrollment public.enrollments%rowtype; b public.blocks%rowtype;
  dest public.block_sessions%rowtype; existing public.enrollments%rowtype;
  used int; refunded_now boolean; result_id uuid;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede reagendar'; end if;
  select * into old_enrollment from public.enrollments where id = p_enrollment_id for update;
  if not found or old_enrollment.status <> 'enrolled' then raise exception 'La inscripción ya no está activa'; end if;
  select * into b from public.blocks where id = p_block_id and active for update;
  if not found or not (extract(isodow from p_date)::int = any(b.weekdays)) then
    raise exception 'El bloque no está activo para ese día';
  end if;
  if (p_date + b.start_time) at time zone 'America/Santiago' <= now() then
    raise exception 'Elige una clase que todavía no haya comenzado';
  end if;
  -- La sesión se crea al confirmar, sin tener que generar semanas de antemano.
  insert into public.block_sessions(block_id, session_date, capacity, teacher_id)
    values (b.id, p_date, b.capacity, b.teacher_id) on conflict (block_id,session_date) do nothing;
  select * into dest from public.block_sessions where block_id = b.id and session_date = p_date for update;
  if dest.status <> 'scheduled' then raise exception 'La clase de destino fue cancelada'; end if;
  if dest.id = old_enrollment.block_session_id then raise exception 'Elige un bloque o una fecha diferente'; end if;
  select * into existing from public.enrollments where block_session_id = dest.id and student_id = old_enrollment.student_id;
  if found and existing.status = 'enrolled' then raise exception 'El alumno ya está inscrito en ese bloque'; end if;
  select count(*) into used from public.enrollments where block_session_id = dest.id and status = 'enrolled';
  if used >= dest.capacity then raise exception 'El bloque de destino no tiene cupos disponibles'; end if;

  update public.enrollments set status = 'cancelled' where id = old_enrollment.id;
  select refunded into refunded_now from public.enrollments where id = old_enrollment.id;
  -- Reagendar por decisión del admin conserva la clase incluso fuera del plazo.
  if old_enrollment.student_plan_id is not null and not refunded_now then
    update public.student_plans set open_box_used = greatest(open_box_used - 1,0),
      status = case when status = 'exhausted' then 'active' else status end
      where id = old_enrollment.student_plan_id;
    update public.enrollments set refunded = true where id = old_enrollment.id;
  end if;
  if existing.id is not null then
    update public.enrollments set status = 'enrolled', source = 'manual', whatsapp_list_id = null where id = existing.id returning id into result_id;
  else
    insert into public.enrollments(block_session_id,student_id,source,created_by)
      values (dest.id,old_enrollment.student_id,'manual',auth.uid()) returning id into result_id;
  end if;
  return jsonb_build_object('enrollment_id',result_id,'session_id',dest.id);
end $$;
revoke all on function public.reschedule_enrollment(uuid,uuid,date) from public, anon;
grant execute on function public.reschedule_enrollment(uuid,uuid,date) to authenticated;
commit;
notify pgrst, 'reload schema';
