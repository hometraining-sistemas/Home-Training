-- Borra los alumnos ficticios (apodo demo_XX) con sus planes, pagos, reservas y asistencias.
-- Las sesiones pasadas creadas para la demo quedan (no afectan los datos reales).
delete from public.payments where student_id in (select id from public.students where nickname like 'demo\_%');
delete from public.students where nickname like 'demo\_%';
