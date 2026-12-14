from datetime import date
import unittest

from lib.edad import aviso_plan, control_plan, edad_en, guardar_nacimiento, leer_fecha, leer_nacimiento, revisar_edad


class Consulta:
    def __init__(self, base, tabla):
        self.base, self.tabla, self.filtro = base, tabla, None

    def select(self, *_):
        return self

    def eq(self, campo, valor):
        self.filtro = (campo, valor)
        return self

    def upsert(self, fila, on_conflict=None):
        self.base.guardado.append((self.tabla, fila, on_conflict))
        return self

    def execute(self):
        if self.base.falla:
            raise RuntimeError('sin columna')
        filas = self.base.datos.get(self.tabla, [])
        if self.filtro:
            filas = [f for f in filas if f.get(self.filtro[0]) == self.filtro[1]]
        return type('R', (), {'data': filas})()


class Base:
    def __init__(self, datos=None, falla=False):
        self.datos, self.falla, self.guardado = datos or {}, falla, []

    def table(self, nombre):
        return Consulta(self, nombre)


class EdadTest(unittest.TestCase):
    def test_edad_antes_y_despues_del_cumpleanos(self):
        self.assertEqual(edad_en('2004-06-15', '2026-06-14'), 21)
        self.assertEqual(edad_en('2004-06-15', '2026-06-15'), 22)

    def test_nacido_el_29_de_febrero(self):
        self.assertEqual(edad_en('2004-02-29', '2026-02-28'), 21)
        self.assertEqual(edad_en('2004-02-29', '2026-03-01'), 22)

    def test_22_cumple_y_23_supera(self):
        self.assertEqual(revisar_edad(22, date(2003, 12, 11), date(2026, 12, 10))[0], 'ok')
        self.assertEqual(revisar_edad(22, date(2003, 12, 10), date(2026, 12, 10))[0], 'supera')

    def test_sin_fecha_y_sin_limite(self):
        self.assertEqual(revisar_edad(22, None, date(2026, 12, 10))[0], 'falta')
        self.assertIsNone(revisar_edad(None, None, date(2026, 12, 10)))

    def test_leer_fecha_escrita(self):
        for texto in ('15/03/2005', '15-3-2005', '15.03.2005', ' 15 3 2005 ', '15032005'):
            self.assertEqual(leer_fecha(texto), (date(2005, 3, 15), ''))
        self.assertEqual(leer_fecha(''), (None, ''))
        for texto in ('31/02/2005', '15/03/05', '2005', 'ayer', '15/03/1890', '15/03/2090'):
            fecha, error = leer_fecha(texto)
            self.assertIsNone(fecha)
            self.assertTrue(error)

    def test_guardar_no_toca_telefono_ni_correo(self):
        base = Base()
        self.assertEqual(guardar_nacimiento(base, 'a1', date(2005, 1, 2)), '')
        self.assertEqual(base.guardado, [('student_contacts', {'student_id': 'a1', 'birth_date': '2005-01-02'}, 'student_id')])

    def test_sin_migracion_la_pantalla_no_falla(self):
        self.assertIn('No se pudo guardar', guardar_nacimiento(Base(falla=True), 'a1', date(2005, 1, 2)))
        self.assertIsNone(leer_nacimiento(Base(falla=True), 'a1'))
        self.assertIsNone(leer_nacimiento(Base({'student_contacts': [{'student_id': 'a1', 'phone': None}]}), 'a1'))

    def test_aviso_en_la_ficha(self):
        base = Base({'plans': [{'id': 'est', 'max_age': 22}, {'id': 'full', 'max_age': None}]})
        plan = {'plan_id': 'est', 'starts_on': '2026-12-01'}
        self.assertIn('El alumno tiene 26 años', aviso_plan(base, plan, '2000-01-01'))
        self.assertIn('Falta la fecha', aviso_plan(base, plan, None))
        self.assertEqual(aviso_plan(base, plan, '2006-01-01'), '')
        self.assertIn('hasta 22 años', control_plan(base, plan, '2006-01-01')[1])
        self.assertEqual(aviso_plan(base, {'plan_id': 'full', 'starts_on': '2026-12-01'}, None), '')
        self.assertEqual(aviso_plan(base, None, None), '')


if __name__ == '__main__':
    unittest.main()
