"""Lógica compartida para asignar planes y registrar pagos (usada por Alumnos y Planes y pagos)."""
from lib.payments import create_plan_payment

METODOS = ["efectivo", "transferencia", "debito", "credito", "otro"]
METODO_TXT = {"efectivo": "Efectivo", "transferencia": "Transferencia", "debito": "Débito", "credito": "Crédito", "otro": "Otro"}


def planes_activos(sb):
    return sb.table("plans").select("*").eq("active", True).order("category").order("months").order("price").execute().data


def asignar_plan(sb, me, alumno_id, plan, inicio, dias, monto, estado_pago, metodo):
    """Crea el plan del alumno (copia los valores del plan) y su pago manual.

    estado_pago: 'paid' o 'pending'. Devuelve el registro del plan creado.
    """
    result = create_plan_payment(sb, alumno_id, plan['id'], inicio, dias, monto, estado_pago, metodo)
    return result['student_plan']
