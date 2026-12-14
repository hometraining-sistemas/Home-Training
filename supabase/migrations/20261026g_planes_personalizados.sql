-- Planes personalizados (lista de precios vigente entregada por el gimnasio).
-- A) Profesores externos: valor por alumno / mensual; incluye sesiones de gimnasio HT según el plan.
insert into public.plans (name, category, open_box_classes, personal_classes, months, validity_days, price, group_size, notes)
select format('Personalizado externo %s · %s sesiones', case g when 1 then '1:1' else '1:2' end, n),
       'personal',
       case n when 8 then 4 when 12 then 6 when 16 then 8 when 20 then 10 else 0 end,
       n, 1, 30, p, g,
       'Profesores externos. Valor por alumno, mensual. Incluye sesiones de gimnasio HT según el plan.'
from (values
  (1,4,26000),(1,8,38000),(1,12,52000),(1,16,65000),(1,20,78000),
  (2,4,38000),(2,8,55000),(2,12,75000),(2,16,90000),(2,20,110000)) as t(g,n,p);

-- B) Entrenamientos personalizados HT, horario peak / no peak. Pareja = valor total de 2 personas.
insert into public.plans (name, category, open_box_classes, personal_classes, months, validity_days, price, group_size, time_slot, notes)
select format('Personalizado HT %s %s · %s sesión(es)', case g when 1 then 'individual' else 'pareja' end,
              case s when 'peak' then 'peak' else 'no peak' end, n),
       'personal', 0, n, 1, 30, p, g, s,
       case when g = 2 then 'Valor total de la pareja (2 personas). Open Box incluido según el plan que se elija: se define con el administrador. Descuentos por compromiso: trimestral 7%, semestral 12%.'
            else 'Open Box incluido según el plan que se elija: se define con el administrador. Descuentos por compromiso: trimestral 7%, semestral 12%.' end
from (values
  (1,'peak',1,20000),(1,'peak',4,75000),(1,'peak',8,139000),(1,'peak',12,195000),(1,'peak',16,245000),(1,'peak',20,289000),
  (2,'peak',1,30000),(2,'peak',4,112500),(2,'peak',8,208500),(2,'peak',12,292500),(2,'peak',16,367500),(2,'peak',20,433500),
  (1,'no_peak',1,17000),(1,'no_peak',4,65000),(1,'no_peak',8,115000),(1,'no_peak',12,165000),(1,'no_peak',16,205000),(1,'no_peak',20,245000),
  (2,'no_peak',1,25500),(2,'no_peak',4,97500),(2,'no_peak',8,172500),(2,'no_peak',12,247500),(2,'no_peak',16,307500),(2,'no_peak',20,367500)) as t(g,s,n,p);
