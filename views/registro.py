import pandas as pd
import streamlit as st
from lib.ui import page_header
from lib.auth import db

page_header("Registro de cambios", "Historial automático de todo lo que se crea, modifica o elimina. No se puede editar ni borrar.")
sb = db()

users = {p["id"]: p["full_name"] for p in sb.table("profiles").select("id,full_name").execute().data}
c1, c2, c3 = st.columns(3)
tabla = c1.selectbox("Tabla", ["(todas)", "students", "student_contacts", "plans", "student_plans", "payments", "blocks",
                               "block_sessions", "enrollments", "attendance", "personal_sessions", "profiles", "time_slots"])
usuario = c2.selectbox("Usuario", ["(todos)"] + list(users.values()))
accion = c3.selectbox("Acción", ["(todas)", "INSERT", "UPDATE", "DELETE", "EXPORT"])

q = sb.table("audit_log").select("*").order("at", desc=True).limit(500)
if tabla != "(todas)":
    q = q.eq("table_name", tabla)
if accion != "(todas)":
    q = q.eq("action", accion)
if usuario != "(todos)":
    uid = next(k for k, v in users.items() if v == usuario)
    q = q.eq("user_id", uid)
rows = q.execute().data

TRAD = {"INSERT": "Creó", "UPDATE": "Modificó", "DELETE": "Eliminó", "EXPORT": "Exportó"}


def detalle(r):
    o, n = r.get("old_data") or {}, r.get("new_data") or {}
    if r["action"] == "UPDATE":
        return "; ".join(f"{k}: {o.get(k)} → {n.get(k)}" for k in n if n.get(k) != o.get(k))
    d = n or o
    return ", ".join(f"{k}={v}" for k, v in list(d.items())[:4]) if d else ""


if rows:
    st.dataframe(pd.DataFrame([{
        "Fecha": pd.to_datetime(r["at"]).tz_convert("America/Santiago").strftime("%d-%m-%Y %H:%M"),
        "Usuario": users.get(r["user_id"], "Sistema"), "Acción": TRAD.get(r["action"], r["action"]),
        "Tabla": r["table_name"], "Detalle": detalle(r)} for r in rows]), hide_index=True, width="stretch")
else:
    st.info("Sin movimientos con esos filtros.")
