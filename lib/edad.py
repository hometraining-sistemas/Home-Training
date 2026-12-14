"""Edad máxima de los planes (por ejemplo, Plan Estudiante: hasta 22 años).

La fecha de nacimiento se guarda en «student_contacts», que solo puede leer el administrador.
El control es un aviso: el administrador puede continuar si autoriza una excepción.
"""
import re
from datetime import date

import streamlit as st

from lib.utils import today_cl

FECHA_MINIMA = date(1920, 1, 1)


def a_fecha(valor):
    return date.fromisoformat(str(valor)[:10]) if valor else None


def edad_en(nacimiento, dia):
    """Años cumplidos en una fecha."""
    nacimiento, dia = a_fecha(nacimiento), a_fecha(dia)
    return dia.year - nacimiento.year - ((dia.month, dia.day) < (nacimiento.month, nacimiento.day))


def revisar_edad(edad_maxima, nacimiento, dia):
    """Devuelve (tipo, mensaje): 'falta', 'supera' u 'ok'. None si el plan no tiene edad máxima."""
    if not edad_maxima:
        return None
    if not nacimiento:
        return 'falta', f'Este plan es hasta {edad_maxima} años. Falta la fecha de nacimiento para comprobar la edad.'
    edad = edad_en(nacimiento, dia)
    if edad > edad_maxima:
        return 'supera', f'Este plan es hasta {edad_maxima} años. El alumno tiene {edad} años al iniciar el plan.'
    return 'ok', f'Este plan es hasta {edad_maxima} años. El alumno tiene {edad} años al iniciar el plan: cumple.'


def leer_nacimiento(sb, alumno_id):
    if not alumno_id:
        return None
    try:
        filas = sb.table('student_contacts').select('*').eq('student_id', alumno_id).execute().data
    except Exception:
        return None
    return a_fecha(filas[0].get('birth_date')) if filas else None


def guardar_nacimiento(sb, alumno_id, nacimiento):
    """Guarda solo la fecha, sin tocar teléfono ni correo. Devuelve '' o un aviso para mostrar."""
    try:
        sb.table('student_contacts').upsert(
            {'student_id': alumno_id, 'birth_date': str(nacimiento) if nacimiento else None}, on_conflict='student_id').execute()
        return ''
    except Exception:
        return ' No se pudo guardar la fecha de nacimiento; agrégala en «Editar datos».'


def leer_fecha(texto):
    """Convierte lo escrito (15/03/2005, 15-3-2005 o 15032005) en fecha. Devuelve (fecha, error)."""
    texto = (texto or '').strip()
    if not texto:
        return None, ''
    partes = re.findall(r'\d+', texto)
    if len(partes) == 1 and len(partes[0]) == 8:
        partes = [partes[0][:2], partes[0][2:4], partes[0][4:]]
    if len(partes) != 3 or len(partes[2]) != 4:
        return None, 'Escribe la fecha como día/mes/año, por ejemplo 15/03/2005.'
    try:
        fecha = date(int(partes[2]), int(partes[1]), int(partes[0]))
    except ValueError:
        return None, 'Esa fecha no existe. Revisa el día y el mes.'
    if not FECHA_MINIMA <= fecha <= today_cl():
        return None, 'Revisa el año de nacimiento.'
    return fecha, ''


def selector_fecha(guardada, clave):
    """Campo para escribir la fecha de nacimiento. Devuelve (fecha, error); vacío da (None, '')."""
    columna, _ = st.columns(2)  # mismo ancho que los demás campos del formulario
    texto = columna.text_input('Fecha de nacimiento (día/mes/año)', value=f'{guardada:%d/%m/%Y}' if guardada else '',
                               placeholder='Ej.: 15/03/2005', max_chars=10, key=clave,
                               help='Se usa para comprobar la edad máxima del plan. Solo la ve el administrador.')
    return leer_fecha(texto)


def campo_nacimiento(sb, plan, alumno_id, inicio, prefijo):
    """Pide la fecha solo si el plan tiene edad máxima y muestra el resultado del control."""
    if not plan.get('max_age'):
        return None
    fecha, error = selector_fecha(leer_nacimiento(sb, alumno_id), f'{prefijo}_nac_{alumno_id or "nuevo"}')
    if error:
        st.caption(f':orange[{error}]')
        return None
    tipo, mensaje = revisar_edad(plan['max_age'], fecha, inicio)
    if tipo == 'supera':
        mensaje = f':orange[{mensaje} Puedes guardarlo igual si autorizas la excepción.]'
    st.caption(mensaje)
    return fecha


def control_plan(sb, plan, nacimiento):
    """Control de edad del plan actual: (tipo, mensaje), o ('', '') si el plan no tiene edad máxima."""
    if not plan or not plan.get('plan_id'):
        return '', ''
    try:
        filas = sb.table('plans').select('max_age').eq('id', plan['plan_id']).execute().data
    except Exception:
        return '', ''
    return revisar_edad(filas[0].get('max_age') if filas else None, nacimiento, plan['starts_on']) or ('', '')


def aviso_plan(sb, plan, nacimiento):
    """Aviso para la ficha: solo si se supera la edad máxima o falta la fecha de nacimiento."""
    tipo, mensaje = control_plan(sb, plan, nacimiento)
    return '' if tipo == 'ok' else mensaje


def mostrar_control(sb, plan, nacimiento, error=''):
    """Texto bajo la fecha en «Editar datos»: el mismo de «Nuevo alumno», en naranjo si hay algo que revisar."""
    tipo, mensaje = ('error', error) if error else control_plan(sb, plan, nacimiento)
    if mensaje:
        st.caption(f':orange[{mensaje}]' if tipo in ('error', 'supera') else mensaje)
