-- HomeTraining · esquema inicial
-- Reglas: RLS en todas las tablas, profes sin acceso a contacto ni pagos, auditoría automática.

create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated;

-- ============ PERFILES ============
create table public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  full_name text not null,
  role text not null default 'teacher' check (role in ('admin','teacher')),
  active boolean not null default false,
  created_at timestamptz not null default now()
);

create function private.is_admin() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.profiles p
                 where p.id = (select auth.uid()) and p.role = 'admin' and p.active);
$$;
create function private.is_staff() returns boolean
language sql stable security definer set search_path = '' as $$
  select exists (select 1 from public.profiles p
                 where p.id = (select auth.uid()) and p.active);
$$;
revoke execute on function private.is_admin(), private.is_staff() from public, anon;
grant execute on function private.is_admin(), private.is_staff() to authenticated;

-- Al crearse un usuario en Auth se crea su perfil INACTIVO; el admin lo activa.
create function private.handle_new_user() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  insert into public.profiles (id, full_name)
  values (new.id, coalesce(new.raw_user_meta_data->>'full_name', new.email));
  return new;
end $$;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function private.handle_new_user();

-- ============ ALUMNOS ============
create table public.students (
  id uuid primary key default gen_random_uuid(),
  full_name text not null,
  nickname text not null,
  active boolean not null default true,
  incomplete boolean not null default false,
  created_via text not null default 'admin' check (created_via in ('admin','teacher','whatsapp')),
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now()
);
create unique index students_nickname_uq on public.students (lower(nickname));

-- Datos de contacto aparte: solo admin
create table public.student_contacts (
  student_id uuid primary key references public.students(id) on delete cascade,
  phone text,
  email text,
  updated_at timestamptz not null default now()
);

-- ============ PLANES ============
create table public.plans (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  open_box_classes int not null default 22 check (open_box_classes >= 0),
  personal_classes int not null default 0 check (personal_classes >= 0),
  validity_days int not null default 30 check (validity_days > 0),
  price numeric(12,0) not null default 0 check (price >= 0),
  active boolean not null default true,
  created_at timestamptz not null default now()
);

-- Contrato del alumno (copia los valores del plan al momento de asignarlo)
create table public.student_plans (
  id uuid primary key default gen_random_uuid(),
  student_id uuid not null references public.students(id) on delete cascade,
  plan_id uuid references public.plans(id),
  plan_name text not null,
  open_box_total int not null default 0,
  personal_total int not null default 0,
  open_box_used int not null default 0,
  personal_used int not null default 0,
  validity_days int not null default 30,
  starts_on date not null default current_date,
  expires_on date,
  status text not null default 'active' check (status in ('active','exhausted','cancelled')),
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now()
);
create index student_plans_student_idx on public.student_plans (student_id, status, expires_on);

create function private.student_plan_defaults() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.expires_on is null then
    new.expires_on := new.starts_on + new.validity_days;
  end if;
  if new.status = 'active'
     and new.open_box_used >= new.open_box_total
     and new.personal_used >= new.personal_total then
    new.status := 'exhausted';
  end if;
  return new;
end $$;
create trigger student_plans_defaults before insert or update on public.student_plans
  for each row execute function private.student_plan_defaults();

-- ============ PAGOS (manuales) ============
create table public.payments (
  id uuid primary key default gen_random_uuid(),
  student_id uuid references public.students(id),
  student_plan_id uuid references public.student_plans(id),
  service_participant_id uuid,
  amount numeric(12,0) not null check (amount >= 0),
  method text check (method in ('efectivo','transferencia','debito','credito','otro')),
  status text not null default 'pending' check (status in ('pending','paid','void')),
  void_reason text,
  paid_at timestamptz,
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now(),
  check (status <> 'void' or void_reason is not null)
);
create index payments_student_idx on public.payments (student_id, status);
create index payments_paid_at_idx on public.payments (paid_at);

-- ============ BLOQUES OPEN BOX ============
create table public.blocks (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  weekdays int[] not null check (weekdays <@ array[1,2,3,4,5,6,7]),   -- 1=lunes ... 7=domingo
  start_time time not null,
  end_time time not null check (end_time > start_time),
  capacity int not null default 12 check (capacity > 0),
  teacher_id uuid references public.profiles(id),
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table public.block_sessions (
  id uuid primary key default gen_random_uuid(),
  block_id uuid not null references public.blocks(id) on delete cascade,
  session_date date not null,
  capacity int not null,
  teacher_id uuid references public.profiles(id),
  status text not null default 'scheduled' check (status in ('scheduled','cancelled')),
  unique (block_id, session_date)
);
create index block_sessions_date_idx on public.block_sessions (session_date);

-- Genera las sesiones por fecha (solo Open Box) para los próximos N días
create function public.generate_block_sessions(p_days int default 14) returns int
language plpgsql security definer set search_path = '' as $$
declare n int;
begin
  if (select auth.uid()) is not null and not private.is_admin() then
    raise exception 'solo admin';
  end if;
  insert into public.block_sessions (block_id, session_date, capacity, teacher_id)
  select b.id, d::date, b.capacity, b.teacher_id
  from public.blocks b
  cross join generate_series(current_date, current_date + p_days, interval '1 day') d
  where b.active and extract(isodow from d)::int = any (b.weekdays)
  on conflict (block_id, session_date) do nothing;
  get diagnostics n = row_count;
  return n;
end $$;
revoke execute on function public.generate_block_sessions(int) from public, anon;
grant execute on function public.generate_block_sessions(int) to authenticated;

-- ============ LISTAS DE WHATSAPP, INSCRIPCIONES Y ASISTENCIA ============
create table public.whatsapp_lists (
  id uuid primary key default gen_random_uuid(),
  for_date date not null,
  raw_text text not null,
  text_hash text not null,
  parsed jsonb,
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now()
);
create index whatsapp_lists_date_idx on public.whatsapp_lists (for_date, text_hash);

create table public.enrollments (
  id uuid primary key default gen_random_uuid(),
  block_session_id uuid not null references public.block_sessions(id) on delete cascade,
  student_id uuid not null references public.students(id) on delete cascade,
  source text not null default 'whatsapp' check (source in ('whatsapp','manual','teacher')),
  whatsapp_list_id uuid references public.whatsapp_lists(id),
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now(),
  unique (block_session_id, student_id)
);
create index enrollments_student_idx on public.enrollments (student_id);

create table public.attendance (
  id uuid primary key default gen_random_uuid(),
  block_session_id uuid not null references public.block_sessions(id) on delete cascade,
  student_id uuid not null references public.students(id) on delete cascade,
  student_plan_id uuid references public.student_plans(id),
  status text not null default 'present' check (status in ('present','absent')),
  recorded_by uuid not null references public.profiles(id) default auth.uid(),
  recorded_at timestamptz not null default now(),
  unique (block_session_id, student_id)
);
create index attendance_student_idx on public.attendance (student_id, recorded_at);
create index attendance_recorded_by_idx on public.attendance (recorded_by, recorded_at);

-- Descuenta clases del plan vigente (el que vence antes y aún tiene saldo)
create function private.attendance_apply() returns trigger
language plpgsql security definer set search_path = '' as $$
declare d date; pid uuid;
begin
  if tg_op = 'INSERT' and new.status = 'present' then
    select session_date into d from public.block_sessions where id = new.block_session_id;
    select id into pid from public.student_plans
      where student_id = new.student_id and status = 'active'
        and open_box_used < open_box_total and starts_on <= d and expires_on >= d
      order by expires_on limit 1;
    if pid is not null then
      new.student_plan_id := pid;
      update public.student_plans set open_box_used = open_box_used + 1 where id = pid;
    end if;
  end if;
  return new;
end $$;
create trigger attendance_before_insert before insert on public.attendance
  for each row execute function private.attendance_apply();

create function private.attendance_revert() returns trigger
language plpgsql security definer set search_path = '' as $$
begin
  if old.student_plan_id is not null and old.status = 'present' then
    update public.student_plans
       set open_box_used = greatest(open_box_used - 1, 0),
           status = case when status = 'exhausted' then 'active' else status end
     where id = old.student_plan_id;
  end if;
  return old;
end $$;
create trigger attendance_after_delete after delete on public.attendance
  for each row execute function private.attendance_revert();

-- ============ CLASES PERSONALIZADAS ============
create table public.personal_sessions (
  id uuid primary key default gen_random_uuid(),
  teacher_id uuid not null references public.profiles(id),
  starts_at timestamptz not null,
  duration_min int not null default 60,
  status text not null default 'scheduled' check (status in ('scheduled','done','cancelled')),
  notes text,
  created_by uuid references public.profiles(id),
  created_at timestamptz not null default now()
);
create index personal_sessions_start_idx on public.personal_sessions (starts_at);

create table public.personal_session_students (
  id uuid primary key default gen_random_uuid(),
  personal_session_id uuid not null references public.personal_sessions(id) on delete cascade,
  student_id uuid references public.students(id),
  external_name text,
  attended boolean,
  recorded_by uuid references public.profiles(id),
  recorded_at timestamptz,
  check ((student_id is not null) <> (external_name is not null))
);
create index pss_session_idx on public.personal_session_students (personal_session_id);

create function private.personal_limit() returns trigger
language plpgsql set search_path = '' as $$
begin
  if (select count(*) from public.personal_session_students
      where personal_session_id = new.personal_session_id) >= 2 then
    raise exception 'una clase personalizada admite máximo 2 personas';
  end if;
  return new;
end $$;
create trigger personal_limit_trg before insert on public.personal_session_students
  for each row execute function private.personal_limit();

-- ============ SERVICIOS EXTRA ============
create table public.extra_services (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  price numeric(12,0) not null default 0,
  active boolean not null default true,
  created_at timestamptz not null default now()
);
create table public.service_participants (
  id uuid primary key default gen_random_uuid(),
  service_id uuid not null references public.extra_services(id) on delete cascade,
  student_id uuid references public.students(id),
  external_name text,
  external_contact text,
  active boolean not null default true,
  created_at timestamptz not null default now(),
  check ((student_id is not null) <> (external_name is not null))
);
create table public.service_sessions (
  id uuid primary key default gen_random_uuid(),
  service_id uuid not null references public.extra_services(id) on delete cascade,
  starts_at timestamptz not null,
  teacher_id uuid references public.profiles(id)
);
create table public.service_attendance (
  id uuid primary key default gen_random_uuid(),
  service_session_id uuid not null references public.service_sessions(id) on delete cascade,
  participant_id uuid not null references public.service_participants(id) on delete cascade,
  recorded_by uuid not null references public.profiles(id) default auth.uid(),
  recorded_at timestamptz not null default now(),
  unique (service_session_id, participant_id)
);
alter table public.payments
  add constraint payments_service_participant_fk
  foreign key (service_participant_id) references public.service_participants(id);
create index service_participants_service_idx on public.service_participants (service_id);
create index service_sessions_service_idx on public.service_sessions (service_id, starts_at);

-- ============ AUDITORÍA (solo se agrega, nadie la edita) ============
create table public.audit_log (
  id bigint generated always as identity primary key,
  at timestamptz not null default now(),
  user_id uuid,
  action text not null,
  table_name text not null,
  record_id text,
  old_data jsonb,
  new_data jsonb
);
create index audit_log_at_idx on public.audit_log (at desc);

create function private.audit() returns trigger
language plpgsql security definer set search_path = '' as $$
declare o jsonb; n jsonb; rid text;
begin
  o := case when tg_op in ('UPDATE','DELETE') then to_jsonb(old) end;
  n := case when tg_op in ('INSERT','UPDATE') then to_jsonb(new) end;
  if tg_table_name = 'student_contacts' then   -- no copiar teléfonos/correos al registro
    o := case when o is not null then '{"cambio":"contacto"}'::jsonb end;
    n := case when n is not null then '{"cambio":"contacto"}'::jsonb end;
  end if;
  rid := coalesce(n->>'id', o->>'id', n->>'student_id', o->>'student_id');
  insert into public.audit_log (user_id, action, table_name, record_id, old_data, new_data)
  values ((select auth.uid()), tg_op, tg_table_name, rid, o, n);
  return null;
end $$;

create function private.audit_immutable() returns trigger
language plpgsql set search_path = '' as $$
begin raise exception 'el registro de cambios no se puede modificar'; end $$;
create trigger audit_log_immutable before update or delete on public.audit_log
  for each row execute function private.audit_immutable();

do $$
declare t text;
begin
  foreach t in array array['profiles','students','student_contacts','plans','student_plans','payments',
    'blocks','block_sessions','enrollments','attendance','personal_sessions','personal_session_students',
    'extra_services','service_participants','service_sessions','service_attendance'] loop
    execute format('create trigger audit_%1$s after insert or update or delete on public.%1$s
                    for each row execute function private.audit()', t);
  end loop;
end $$;

-- ============ PERMISOS Y RLS ============
revoke all on all tables in schema public from anon;
revoke all on all functions in schema public from anon;
alter default privileges in schema public revoke all on tables from anon;
revoke update, delete, truncate on public.audit_log from authenticated;

do $$
declare t text;
begin
  foreach t in array array['profiles','students','student_contacts','plans','student_plans','payments',
    'blocks','block_sessions','whatsapp_lists','enrollments','attendance','personal_sessions',
    'personal_session_students','extra_services','service_participants','service_sessions',
    'service_attendance','audit_log'] loop
    execute format('alter table public.%I enable row level security', t);
  end loop;
end $$;

-- Solo admin (todo)
do $$
declare t text;
begin
  foreach t in array array['student_contacts','plans','payments','whatsapp_lists'] loop
    execute format('create policy %1$s_admin on public.%1$s for all to authenticated
                    using ((select private.is_admin())) with check ((select private.is_admin()))', t);
  end loop;
end $$;

-- Staff lee, admin escribe
do $$
declare t text;
begin
  foreach t in array array['profiles','student_plans','blocks','block_sessions','personal_sessions',
    'extra_services','service_participants','service_sessions'] loop
    execute format('create policy %1$s_read on public.%1$s for select to authenticated
                    using ((select private.is_staff()))', t);
    execute format('create policy %1$s_ins on public.%1$s for insert to authenticated
                    with check ((select private.is_admin()))', t);
    execute format('create policy %1$s_upd on public.%1$s for update to authenticated
                    using ((select private.is_admin())) with check ((select private.is_admin()))', t);
    execute format('create policy %1$s_del on public.%1$s for delete to authenticated
                    using ((select private.is_admin()))', t);
  end loop;
end $$;

-- Alumnos: staff lee; admin todo; profe puede crear alumnos incompletos
create policy students_read on public.students for select to authenticated using ((select private.is_staff()));
create policy students_ins on public.students for insert to authenticated
  with check ((select private.is_admin()) or ((select private.is_staff()) and incomplete and created_via = 'teacher'));
create policy students_upd on public.students for update to authenticated
  using ((select private.is_admin())) with check ((select private.is_admin()));
create policy students_del on public.students for delete to authenticated using ((select private.is_admin()));

-- Inscripciones: staff lee y agrega; borra admin
create policy enroll_read on public.enrollments for select to authenticated using ((select private.is_staff()));
create policy enroll_ins on public.enrollments for insert to authenticated with check ((select private.is_staff()));
create policy enroll_upd on public.enrollments for update to authenticated
  using ((select private.is_admin())) with check ((select private.is_admin()));
create policy enroll_del on public.enrollments for delete to authenticated using ((select private.is_admin()));

-- Asistencia: staff registra a su nombre; corrige/borra admin
create policy att_read on public.attendance for select to authenticated using ((select private.is_staff()));
create policy att_ins on public.attendance for insert to authenticated
  with check ((select private.is_staff()) and recorded_by = (select auth.uid()));
create policy att_upd on public.attendance for update to authenticated
  using ((select private.is_admin())) with check ((select private.is_admin()));
create policy att_del on public.attendance for delete to authenticated using ((select private.is_admin()));

create policy sattend_read on public.service_attendance for select to authenticated using ((select private.is_staff()));
create policy sattend_ins on public.service_attendance for insert to authenticated
  with check ((select private.is_staff()) and recorded_by = (select auth.uid()));
create policy sattend_del on public.service_attendance for delete to authenticated using ((select private.is_admin()));

-- Personalizadas: participantes los agrega admin; staff marca asistencia a su nombre
create policy pss_read on public.personal_session_students for select to authenticated using ((select private.is_staff()));
create policy pss_ins on public.personal_session_students for insert to authenticated with check ((select private.is_admin()));
create policy pss_upd on public.personal_session_students for update to authenticated
  using ((select private.is_staff())) with check ((select private.is_staff()) and recorded_by = (select auth.uid()));
create policy pss_del on public.personal_session_students for delete to authenticated using ((select private.is_admin()));

-- Registro de cambios: solo admin lo lee; nadie escribe directo
create policy audit_read on public.audit_log for select to authenticated using ((select private.is_admin()));
