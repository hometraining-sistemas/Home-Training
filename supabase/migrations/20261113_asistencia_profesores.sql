-- Registro confirmado por administrador. No contiene tarifas ni pagos.
begin;
create table public.teacher_presence (
 id uuid primary key default gen_random_uuid(),
 teacher_id uuid not null references public.profiles(id),
 work_date date not null,
 scope text not null check(scope in ('class','morning','afternoon','day')),
 class_kind text check(class_kind in ('open_box','personal','activity','service')),
 session_id uuid,
 class_label text,
 status text not null check(status in ('confirmed','absent','void')),
 note text not null default '',
 confirmed_by uuid not null references public.profiles(id),
 confirmed_at timestamptz not null default now(),
 check((scope='class' and session_id is not null and class_kind is not null) or
       (scope<>'class' and session_id is null and class_kind is null))
);
create unique index teacher_presence_class_key on public.teacher_presence(teacher_id,work_date,class_kind,session_id) where scope='class';
create unique index teacher_presence_shift_key on public.teacher_presence(teacher_id,work_date,scope) where scope<>'class';
alter table public.teacher_presence enable row level security;
revoke all on public.teacher_presence from anon,authenticated;
grant select on public.teacher_presence to authenticated;
create policy teacher_presence_admin_read on public.teacher_presence for select to authenticated using(private.is_admin());
create trigger audit_teacher_presence after insert or update or delete on public.teacher_presence for each row execute function private.audit();

create function public.save_teacher_presence(p_teacher_id uuid,p_work_date date,p_scope text,p_status text,
 p_class_kind text default null,p_session_id uuid default null,p_note text default '') returns uuid
language plpgsql security definer set search_path='' as $$
declare class_day date; label text; rid uuid; previous public.teacher_presence%rowtype;
begin
 if not private.is_admin() then raise exception 'Solo el administrador puede confirmar la asistencia de profesores';end if;
 if not exists(select 1 from public.profiles where id=p_teacher_id and role='teacher') then raise exception 'Selecciona un profesor';end if;
 if p_work_date is null or p_work_date>(now() at time zone 'America/Santiago')::date then raise exception 'No puedes confirmar una jornada futura';end if;
 if p_scope is null or p_scope not in ('class','morning','afternoon','day') or p_status is null or p_status not in ('confirmed','absent','void') then raise exception 'Selecciona el tipo y estado del registro';end if;
 if length(coalesce(p_note,''))>500 or (p_status in ('absent','void') and length(btrim(coalesce(p_note,'')))<5) then raise exception 'Indica el motivo de la ausencia o anulación (mínimo 5 caracteres)';end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_teacher_id::text||':'||p_work_date::text,32));
 if p_scope='class' then
  select * into previous from public.teacher_presence where teacher_id=p_teacher_id and work_date=p_work_date and scope='class' and class_kind=p_class_kind and session_id=p_session_id for update;
  if p_status='void' and previous.id is not null then
   class_day:=previous.work_date;label:=previous.class_label;
  elsif p_class_kind='open_box' then
   select s.session_date,'OpenBox · '||b.name||' · '||b.start_time::text into class_day,label from public.block_sessions s join public.blocks b on b.id=s.block_id where s.id=p_session_id;
  elsif p_class_kind='personal' then
   select (starts_at at time zone 'America/Santiago')::date,'Clase personalizada · '||to_char(starts_at at time zone 'America/Santiago','HH24:MI') into class_day,label from public.personal_sessions where id=p_session_id;
  elsif p_class_kind='activity' then
   select (s.starts_at at time zone 'America/Santiago')::date,a.name||' · '||to_char(s.starts_at at time zone 'America/Santiago','HH24:MI') into class_day,label from public.activity_sessions s join public.activities a on a.id=s.activity_id where s.id=p_session_id;
  elsif p_class_kind='service' then
   select (s.starts_at at time zone 'America/Santiago')::date,e.name||' · '||to_char(s.starts_at at time zone 'America/Santiago','HH24:MI') into class_day,label from public.service_sessions s join public.extra_services e on e.id=s.service_id where s.id=p_session_id;
  else raise exception 'Selecciona una modalidad de clase válida';end if;
  if class_day is distinct from p_work_date then raise exception 'La clase no corresponde a la fecha seleccionada';end if;
 else
  if p_class_kind is not null or p_session_id is not null then raise exception 'Una jornada no debe incluir una clase';end if;
  select * into previous from public.teacher_presence where teacher_id=p_teacher_id and work_date=p_work_date and scope=p_scope for update;
  if p_status<>'void' and exists(select 1 from public.teacher_presence where teacher_id=p_teacher_id and work_date=p_work_date and status<>'void' and
    ((p_scope='day' and scope in ('morning','afternoon')) or (p_scope in ('morning','afternoon') and scope='day'))) then
   raise exception 'Ya existe un registro de día completo o medio día para esa fecha. Anúlalo antes de cambiar el tipo';
  end if;
 end if;
 if previous.id is not null then
  if previous.status=p_status and previous.note=btrim(coalesce(p_note,'')) then return previous.id;end if;
  update public.teacher_presence set status=p_status,note=btrim(coalesce(p_note,'')),confirmed_by=auth.uid(),confirmed_at=now() where id=previous.id;
  return previous.id;
 end if;
 if p_status='void' then raise exception 'No hay un registro previo para anular';end if;
 insert into public.teacher_presence(teacher_id,work_date,scope,class_kind,session_id,class_label,status,note,confirmed_by)
 values(p_teacher_id,p_work_date,p_scope,p_class_kind,p_session_id,label,p_status,btrim(coalesce(p_note,'')),auth.uid()) returning id into rid;
 return rid;
end $$;
revoke all on function public.save_teacher_presence(uuid,date,text,text,text,uuid,text) from public,anon;
grant execute on function public.save_teacher_presence(uuid,date,text,text,text,uuid,text) to authenticated;
commit;
notify pgrst,'reload schema';
