-- Ejecutar una vez en Supabase > SQL Editor. No modifica pagos ni planes existentes.
-- Actividades grupales independientes de OpenBox, personalizados y servicios clínicos.
begin;

create table public.activities (
  id uuid primary key default gen_random_uuid(),
  name text not null check (length(btrim(name)) between 2 and 80),
  active boolean not null default true,
  created_at timestamptz not null default now(),
  check (lower(btrim(name)) not in ('openbox', 'open box', 'personalizado', 'personalizados'))
);
create unique index activities_name_key on public.activities (lower(btrim(name)));

create table public.activity_sessions (
  id uuid primary key default gen_random_uuid(),
  activity_id uuid not null references public.activities(id),
  starts_at timestamptz not null,
  duration_minutes int not null default 60 check (duration_minutes between 15 and 480),
  capacity int not null check (capacity between 1 and 100),
  teacher_id uuid references public.profiles(id),
  status text not null default 'scheduled' check (status in ('scheduled', 'cancelled')),
  created_at timestamptz not null default now(),
  unique(activity_id, starts_at)
);
create index activity_sessions_start_idx on public.activity_sessions(starts_at);

create table public.activity_enrollments (
  id uuid primary key default gen_random_uuid(),
  session_id uuid not null references public.activity_sessions(id) on delete cascade,
  student_id uuid references public.students(id),
  external_name text check (length(btrim(external_name)) between 2 and 120),
  status text not null default 'enrolled' check (status in ('enrolled', 'cancelled')),
  whatsapp_list_id uuid references public.whatsapp_lists(id),
  created_by uuid not null references public.profiles(id) default auth.uid(),
  created_at timestamptz not null default now(),
  check ((student_id is not null) <> (external_name is not null))
);
create unique index activity_enrollment_student_key on public.activity_enrollments(session_id, student_id) where student_id is not null;
create unique index activity_enrollment_external_key on public.activity_enrollments(session_id, lower(btrim(external_name))) where external_name is not null;

create table public.activity_attendance (
  enrollment_id uuid primary key references public.activity_enrollments(id) on delete cascade,
  status text not null check (status in ('present', 'absent')),
  recorded_by uuid not null references public.profiles(id) default auth.uid(),
  recorded_at timestamptz not null default now()
);

-- Mismos permisos de lectura que las clases actuales; solo admin programa e inscribe.
do $$
declare t text;
begin
  foreach t in array array['activities','activity_sessions','activity_enrollments'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon', t);
    execute format('grant select, insert, update, delete on public.%I to authenticated', t);
    execute format('create policy %1$s_read on public.%1$s for select to authenticated using ((select private.is_staff()))', t);
    execute format('create policy %1$s_admin on public.%1$s for all to authenticated using ((select private.is_admin())) with check ((select private.is_admin()))', t);
    execute format('create trigger audit_%1$s after insert or update or delete on public.%1$s for each row execute function private.audit()', t);
  end loop;
end $$;

alter table public.activity_attendance enable row level security;
revoke all on public.activity_attendance from anon;
grant select, insert, update, delete on public.activity_attendance to authenticated;
create policy activity_attendance_read on public.activity_attendance for select to authenticated using ((select private.is_staff()));
create policy activity_attendance_admin on public.activity_attendance for all to authenticated
  using ((select private.is_admin())) with check ((select private.is_admin()));
create policy activity_attendance_teacher_insert on public.activity_attendance for insert to authenticated
  with check (recorded_by = (select auth.uid()) and exists (
    select 1 from public.activity_enrollments e join public.activity_sessions s on s.id = e.session_id
    where e.id = enrollment_id and e.status = 'enrolled' and s.status = 'scheduled' and s.teacher_id = (select auth.uid())
  ));
create trigger audit_activity_attendance after insert or update or delete on public.activity_attendance
  for each row execute function private.audit();

-- Importación atómica: si una fila falla, no queda una lista guardada a medias.
-- También permite actualizar OpenBox sin exigir que el cliente escriba varias tablas.
create function public.import_registration_lists(p_text text, p_entries jsonb)
returns jsonb language plpgsql security invoker set search_path = '' as $$
declare
  e jsonb; sid uuid; student uuid; list_id uuid; d date; existing uuid;
  n int := 0; skipped int := 0; used int; cap int; nm text; k text; lock_key text;
begin
  if not private.is_admin() then raise exception 'Solo el administrador puede importar listas'; end if;
  if jsonb_typeof(p_entries) is distinct from 'array' or jsonb_array_length(p_entries) = 0
     or jsonb_array_length(p_entries) > 1000 then
    raise exception 'La lista debe tener entre 1 y 1000 inscripciones';
  end if;
  -- Orden consistente para evitar bloqueos cruzados entre dos importaciones.
  for lock_key in select distinct (v->>'kind') || ':' || (v->>'session_id') from jsonb_array_elements(p_entries) v order by 1 loop
    perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(lock_key, 0));
  end loop;
  for e in select value from jsonb_array_elements(p_entries) loop
    k := e->>'kind'; sid := (e->>'session_id')::uuid;
    if k = 'open_box' then
      select s.session_date, s.capacity into d, cap from public.block_sessions s where s.id = sid and s.status = 'scheduled' for update;
    elsif k = 'activity' then
      select (s.starts_at at time zone 'America/Santiago')::date, s.capacity into d, cap
        from public.activity_sessions s join public.activities a on a.id = s.activity_id
        where s.id = sid and s.status = 'scheduled' and a.active for update of s;
    else raise exception 'Tipo de clase no válido'; end if;
    if not found then raise exception 'La clase ya no está disponible'; end if;
    student := nullif(e->>'student_id', '')::uuid;
    nm := btrim(e->>'name');
    if student is not null and not exists(select 1 from public.students where id = student and active) then
      raise exception 'Uno de los alumnos ya no está activo';
    end if;
    -- Comprobar duplicados ANTES del INSERT de OpenBox: su trigger descuenta al reservar.
    if k = 'open_box' and student is not null and exists(
      select 1 from public.enrollments where block_session_id = sid and student_id = student
    ) then skipped := skipped + 1; continue; end if;
    if k = 'activity' and exists(
      select 1 from public.activity_enrollments x where x.session_id = sid and
        ((student is not null and x.student_id = student) or
         (student is null and x.student_id is null and lower(btrim(x.external_name)) = lower(nm)))
    ) then skipped := skipped + 1; continue; end if;
    if k = 'open_box' then
      select count(*) into used from public.enrollments where block_session_id = sid and status = 'enrolled';
    else
      select count(*) into used from public.activity_enrollments where session_id = sid and status = 'enrolled';
    end if;
    if used >= cap then raise exception 'Una de las clases ya no tiene cupos. Revisa la lista antes de confirmar'; end if;
    if student is null then
      if nm is null or length(nm) < 2 or length(nm) > 120 then raise exception 'Nombre no válido'; end if;
      if k = 'open_box' then
        -- Un alumno nuevo se reutiliza en todos los bloques de esta importación.
        select id into student from public.students where active and lower(btrim(nickname)) = lower(nm) limit 1;
        if student is null then
          insert into public.students(full_name, nickname, incomplete, created_via, created_by)
            values (nm, nm, true, 'whatsapp', auth.uid()) returning id into student;
        end if;
        if exists(select 1 from public.enrollments where block_session_id = sid and student_id = student) then
          skipped := skipped + 1; continue;
        end if;
      end if;
    end if;
    -- Una copia de respaldo por fecha y llamada; la transacción la elimina si hay errores.
    select id into list_id from public.whatsapp_lists
      where for_date = d and raw_text = p_text and created_by = auth.uid()
      order by created_at desc limit 1;
    if list_id is null then
      insert into public.whatsapp_lists(for_date, raw_text, text_hash, parsed, created_by)
        values (d, p_text, md5(p_text), jsonb_build_object('entries', p_entries), auth.uid()) returning id into list_id;
    end if;
    if k = 'open_box' then
      insert into public.enrollments(block_session_id, student_id, source, whatsapp_list_id, created_by)
        values (sid, student, 'whatsapp', list_id, auth.uid());
    else
      insert into public.activity_enrollments(session_id, student_id, external_name, whatsapp_list_id, created_by)
        values (sid, student, case when student is null then nm else null end, list_id, auth.uid());
    end if;
    n := n + 1;
  end loop;
  return jsonb_build_object('inserted', n, 'skipped', skipped);
end $$;
revoke all on function public.import_registration_lists(text, jsonb) from public, anon;
grant execute on function public.import_registration_lists(text, jsonb) to authenticated;

commit;
notify pgrst, 'reload schema';
