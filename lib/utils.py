from datetime import date, datetime
from zoneinfo import ZoneInfo

TZ = ZoneInfo("America/Santiago")
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def today_cl() -> date:
    return datetime.now(TZ).date()


def clp(n) -> str:
    return "$" + f"{int(n or 0):,}".replace(",", ".")


def hhmm(t) -> str:
    return str(t)[:5]


def dias_txt(weekdays) -> str:
    return ", ".join(DIAS[d - 1] for d in sorted(weekdays or []))


def student_label(s: dict) -> str:
    return f"{s['nickname']} · {s['full_name']}"


DIAS_LARGO = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_larga(d: date) -> str:
    return f"{DIAS_LARGO[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def fecha_corta(d) -> str:
    d = date.fromisoformat(str(d)[:10])
    return f"{d.day} {MESES[d.month - 1][:3]}"


def secreto(nombre: str, defecto: str = "") -> str:
    """Lee un valor opcional de los secretos de Streamlit sin fallar si no existe."""
    import streamlit as st
    try:
        return str(st.secrets.get(nombre, defecto))
    except Exception:
        return defecto
