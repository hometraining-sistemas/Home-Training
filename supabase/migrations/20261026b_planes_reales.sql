-- Ajustes con los planes reales de HOME TRAINING
-- NULL en la cantidad de clases = clases ilimitadas.

alter table public.plans
  alter column open_box_classes drop not null,
  alter column open_box_classes drop default,
  add column category text not null default 'open_box' check (category in ('open_box','personal')),
  add column months int not null default 1 check (months > 0),
  add column recovery_sessions int not null default 0 check (recovery_sessions >= 0),
  add column max_age int,
  add column weekly_limit int,
  add column allowed_blocks text[],
  add column group_size int check (group_size in (1,2)),
  add column time_slot text check (time_slot in ('peak','no_peak')),
  add column notes text;

alter table public.student_plans
  alter column open_box_total drop not null,
  alter column open_box_total drop default,
  add column recovery_total int not null default 0,
  add column recovery_used int not null default 0;

alter table public.extra_services
  add column price_external numeric(12,0);

create or replace function private.student_plan_defaults() returns trigger
language plpgsql set search_path = '' as $$
begin
  if new.expires_on is null then
    new.expires_on := new.starts_on + new.validity_days;
  end if;
  if new.status = 'active'
     and new.open_box_total is not null and new.open_box_used >= new.open_box_total
     and new.personal_used >= new.personal_total then
    new.status := 'exhausted';
  end if;
  return new;
end $$;

create or replace function private.attendance_apply() returns trigger
language plpgsql security definer set search_path = '' as $$
declare d date; pid uuid;
begin
  if tg_op = 'INSERT' and new.status = 'present' then
    select session_date into d from public.block_sessions where id = new.block_session_id;
    select id into pid from public.student_plans
      where student_id = new.student_id and status = 'active'
        and (open_box_total is null or open_box_used < open_box_total)
        and starts_on <= d and expires_on >= d
      order by expires_on limit 1;
    if pid is not null then
      new.student_plan_id := pid;
      update public.student_plans set open_box_used = open_box_used + 1 where id = pid;
    end if;
  end if;
  return new;
end $$;

-- ===== Bloques reales (máx. 12 personas). L-V: A-E; F solo lunes a jueves; sábado A y B.
insert into public.blocks (name, weekdays, start_time, end_time, capacity) values
 ('A', '{1,2,3,4,5}', '08:00', '09:30', 12),
 ('B', '{1,2,3,4,5}', '09:30', '11:00', 12),
 ('C', '{1,2,3,4,5}', '11:00', '12:30', 12),
 ('D', '{1,2,3,4,5}', '16:30', '18:00', 12),
 ('E', '{1,2,3,4,5}', '18:00', '19:30', 12),
 ('F', '{1,2,3,4}',   '19:30', '21:00', 12),
 ('A', '{6}',         '09:00', '10:30', 12),
 ('B', '{6}',         '10:30', '12:00', 12);

-- ===== Planes Open Box (precio en CLP). Mensuales y multimes.
insert into public.plans (name, category, open_box_classes, months, validity_days, price, recovery_sessions, max_age, weekly_limit, allowed_blocks, notes) values
 ('Estudiante',           'open_box', 12,   1, 30,  35000, 0, 22, null, '{A,B,C,D}', 'Hasta 22 años. Lunes a viernes. Bloques A-D.'),
 ('12 Sesiones',          'open_box', 12,   1, 30,  57000, 0, null, 3,   null, 'Hasta 3 clases por semana.'),
 ('Full',                 'open_box', null, 1, 30,  69000, 0, null, null, null, 'Clases ilimitadas.'),
 ('Full + Recovery',      'open_box', null, 1, 30,  85000, 1, null, null, null, 'Clases ilimitadas + 1 sesión de Recovery al mes (sujeto a disponibilidad).'),
 ('Estudiante 3 meses',   'open_box', 36,   3, 90,  98000, 0, 22, null, '{A,B,C,D}', '7% de descuento.'),
 ('12 Sesiones 3 meses',  'open_box', 36,   3, 90, 159000, 0, null, 3,   null, '7% de descuento.'),
 ('Full 3 meses',         'open_box', null, 3, 90, 193000, 0, null, null, null, '7% de descuento.'),
 ('Full + Recovery 3 meses','open_box', null, 3, 90, 237000, 3, null, null, null, '7% de descuento.'),
 ('Estudiante 6 meses',   'open_box', 72,   6, 180, 184000, 0, 22, null, '{A,B,C,D}', '12% de descuento.'),
 ('12 Sesiones 6 meses',  'open_box', 72,   6, 180, 301000, 0, null, 3,   null, '12% de descuento.'),
 ('Full 6 meses',         'open_box', null, 6, 180, 363000, 0, null, null, null, '12% de descuento.'),
 ('Full + Recovery 6 meses','open_box', null, 6, 180, 449000, 6, null, null, null, '12% de descuento.'),
 ('Estudiante 12 meses',  'open_box', 144,  12, 365, 357000, 0, 22, null, '{A,B,C,D}', '15% de descuento.'),
 ('12 Sesiones 12 meses', 'open_box', 144,  12, 365, 587000, 0, null, 3,   null, '15% de descuento.'),
 ('Full 12 meses',        'open_box', null, 12, 365, 707000, 0, null, null, null, '15% de descuento.'),
 ('Full + Recovery 12 meses','open_box', null, 12, 365, 867000, 12, null, null, null, '15% de descuento.');

-- ===== Servicio extra: Recovery (kinesiólogo). Alumno $18.000, externo $30.000.
insert into public.extra_services (name, price, price_external) values ('Recovery', 18000, 30000);

-- Sesiones de los próximos 14 días
select public.generate_block_sessions(14);
