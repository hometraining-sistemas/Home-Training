-- Aplicada directamente en Supabase (versión 20261026170606). Copia para control de versiones.
-- Las clases Open Box se descuentan al RESERVAR; cancelar a tiempo devuelve la clase.
create table public.time_slots (
  id uuid primary key default gen_random_uuid(),
  kind text not null check (kind in ('peak','no_peak')),
  start_time time not null,
  end_time time not null check (end_time > start_time),
  active boolean not null default true
);
alter table public.time_slots enable row level security;
create policy time_slots_read on public.time_slots for select to authenticated using ((select private.is_staff()));
create policy time_slots_ins on public.time_slots for insert to authenticated with check ((select private.is_admin()));
create policy time_slots_upd on public.time_slots for update to authenticated using ((select private.is_admin())) with check ((select private.is_admin()));
create policy time_slots_del on public.time_slots for delete to authenticated using ((select private.is_admin()));
create trigger audit_time_slots after insert or update or delete on public.time_slots
  for each row execute function private.audit();
insert into public.time_slots (kind, start_time, end_time) values
  ('peak','07:00','09:00'), ('peak','17:00','20:00'), ('no_peak','10:00','15:00');

alter table public.blocks
  add column cancel_days_before int not null default 1 check (cancel_days_before >= 0),
  add column cancel_until time not null default '19:00';
update public.blocks set cancel_days_before = 0, cancel_until = '11:00' where start_time >= '13:00';

alter table public.enrollments
  add column status text not null default 'enrolled' check (status in ('enrolled','cancelled')),
  add column student_plan_id uuid references public.student_plans(id),
  add column cancelled_at timestamptz,
  add column refunded boolean not null default false;
create index enrollments_plan_idx on public.enrollments (student_plan_id);

drop trigger attendance_before_insert on public.attendance;
drop trigger attendance_after_delete on public.attendance;
drop function private.attendance_apply();
drop function private.attendance_revert();

create function private.pick_plan(p_student uuid, p_date date) returns uuid
language sql stable security definer set search_path = '' as $$
  select id from public.student_plans
   where student_id = p_student and status = 'active'
     and (open_box_total is null or open_box_used < open_box_total)
     and starts_on <= p_date and expires_on >= p_date
   order by expires_on limit 1;
$$;
revoke execute on function private.pick_plan(uuid, date) from public, anon, authenticated;

create function private.enrollment_before_insert() returns trigger
language plpgsql security definer set search_path = '' as $$
declare d date; pid uuid;
begin
  select session_date into d from public.block_sessions where id = new.block_session_id;
  pid := private.pick_plan(new.student_id, d);
  if pid is not null then
    new.student_plan_id := pid;
    update public.student_plans set open_box_used = open_box_used + 1 where id = pid;
  end if;
  return new;
end $$;
create trigger enrollment_bi before insert on public.enrollments
  for each row execute function private.enrollment_before_insert();

create function private.enrollment_before_update() returns trigger
language plpgsql security definer set search_path = '' as $$
declare dl timestamptz; d date; pid uuid;
begin
  if old.status = 'enrolled' and new.status = 'cancelled' then
    new.cancelled_at := now();
    if new.student_plan_id is not null then
      select ((s.session_date - b.cancel_days_before)::timestamp + b.cancel_until) at time zone 'America/Santiago'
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
create trigger enrollment_bu before update on public.enrollments
  for each row execute function private.enrollment_before_update();

create function private.enrollment_after_delete() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if old.status = 'enrolled' and old.student_plan_id is not null then
    update public.student_plans
       set open_box_used = greatest(open_box_used - 1, 0),
           status = case when status = 'exhausted' then 'active' else status end
     where id = old.student_plan_id;
  end if;
  return old;
end $$;
create trigger enrollment_ad after delete on public.enrollments
  for each row execute function private.enrollment_after_delete();

create function private.personal_attendance() returns trigger
language plpgsql security definer set search_path = '' as $$
declare pid uuid;
begin
  if new.attended is true and old.attended is distinct from true and new.student_id is not null then
    select id into pid from public.student_plans
     where student_id = new.student_id and status = 'active' and personal_used < personal_total
     order by expires_on limit 1;
    if pid is not null then
      update public.student_plans set personal_used = personal_used + 1 where id = pid;
    end if;
  end if;
  return new;
end $$;
create trigger personal_attendance_trg after update on public.personal_session_students
  for each row execute function private.personal_attendance();
