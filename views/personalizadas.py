from datetime import datetime, time, timedelta

import pandas as pd
import streamlit as st
from lib.ui import page_header
from lib.auth import db, current_profile, is_admin
from lib.utils import DIAS, TZ, today_cl, hhmm, student_label

page_header("Clases personalizadas", "Agenda, asistencia y nuevas clases personalizadas (máximo 2 personas por clase)")
sb = db()
me = current_profile()["id"]
admin = is_admin()

slots = sb.table("time_slots").select("kind,start_time,end_time").eq("active", True).execute().data


def franja(dt: datetime) -> str:
    t = dt.astimezone(TZ).time()
    for s in slots:
        if pd.to_datetime(s["start_time"]).time() <= t < pd.to_datetime(s["end_time"]).time():
            return "Peak" if s["kind"] == "peak" else "No peak"
    return "Fuera de tramo"


tabs = st.tabs(["Agenda y asistencia"] + (["Agendar nueva"] if admin else []))

with tabs[0]:
    c1, c2 = st.columns(2)
    d1 = c1.date_input("Desde", value=today_cl() - timedelta(days=1))
    d2 = c2.date_input("Hasta", value=today_cl() + timedelta(days=14))
    rows = sb.table("personal_sessions").select(
        "id,starts_at,duration_min,status,notes,profiles!personal_sessions_teacher_id_fkey(full_name),"
        "personal_session_students(id,external_name,attended,student_id,students(nickname,full_name))") \
        .gte("starts_at", datetime.combine(d1, time.min, TZ).isoformat()) \
        .lte("starts_at", datetime.combine(d2, time.max, TZ).isoformat()).order("starts_at").execute().data
    if not rows:
        st.info("No hay clases personalizadas en este período.")
    for r in rows:
        ini = pd.to_datetime(r["starts_at"]).tz_convert(TZ)
        nombres = [(p["students"]["nickname"] if p["students"] else f"{p['external_name']} (externo)") for p in r["personal_session_students"]]
        estado = {"scheduled": "", "done": " ✔", "cancelled": " ❌ cancelada"}[r["status"]]
        with st.expander(f"{DIAS[ini.weekday()]} {ini.strftime('%d-%m %H:%M')} · {r['profiles']['full_name']} · {', '.join(nombres) or 'sin alumnos'} · {franja(ini)}{estado}"):
            if r["notes"]:
                st.caption(r["notes"])
            for p in r["personal_session_students"]:
                nombre = p["students"]["nickname"] if p["students"] else f"{p['external_name']} (externo)"
                if p["attended"]:
                    st.write(f"✅ {nombre} · asistió")
                elif r["status"] == "scheduled":
                    if st.button(f"Marcar asistencia · {nombre}", key=f"as{p['id']}"):
                        sb.table("personal_session_students").update({"attended": True, "recorded_by": me,
                                                                      "recorded_at": datetime.now(TZ).isoformat()}).eq("id", p["id"]).execute()
                        st.rerun()
                else:
                    st.write(f"• {nombre}")
            if admin and r["status"] == "scheduled":
                a, b = st.columns(2)
                if a.button("Dar por realizada", key=f"dn{r['id']}"):
                    sb.table("personal_sessions").update({"status": "done"}).eq("id", r["id"]).execute()
                    st.rerun()
                if b.button("Cancelar clase", key=f"cn{r['id']}"):
                    sb.table("personal_sessions").update({"status": "cancelled"}).eq("id", r["id"]).execute()
                    st.rerun()

if admin:
    with tabs[1]:
        st.caption("Máximo 2 personas por clase. Pueden ser alumnos del gimnasio o personas externas.")
        profs = sb.table("profiles").select("id,full_name").eq("active", True).order("full_name").execute().data
        alumnos = sb.table("students").select("id,full_name,nickname").eq("active", True).order("full_name").execute().data
        with st.form("nueva_personal", clear_on_submit=True):
            prof = st.selectbox("Profesor", profs, format_func=lambda p: p["full_name"])
            c1, c2, c3 = st.columns(3)
            dia = c1.date_input("Fecha", value=today_cl())
            hora = c2.time_input("Hora", value=time(10, 0), step=1800)
            dur = c3.number_input("Duración (min)", min_value=30, value=60, step=15)
            st.markdown("**Persona 1**")
            a1 = st.selectbox("Alumno", alumnos, format_func=student_label, index=None, placeholder="Alumno del gimnasio", key="a1")
            e1 = st.text_input("…o nombre de persona externa", key="e1")
            st.markdown("**Persona 2 (opcional)**")
            a2 = st.selectbox("Alumno", alumnos, format_func=student_label, index=None, placeholder="Alumno del gimnasio", key="a2")
            e2 = st.text_input("…o nombre de persona externa", key="e2")
            notas = st.text_input("Notas")
            if st.form_submit_button("Agendar", type="primary"):
                personas = []
                for a, e in ((a1, e1), (a2, e2)):
                    if a and e.strip():
                        st.error("En cada persona elige alumno O escribe un nombre externo, no ambos.")
                        st.stop()
                    if a:
                        personas.append({"student_id": a["id"]})
                    elif e.strip():
                        personas.append({"external_name": e.strip()})
                if not personas:
                    st.error("Agrega al menos una persona.")
                else:
                    inicio = datetime.combine(dia, hora, TZ)
                    s = sb.table("personal_sessions").insert({"teacher_id": prof["id"], "starts_at": inicio.isoformat(),
                                                              "duration_min": int(dur), "notes": notas or None, "created_by": me}).execute().data[0]
                    sb.table("personal_session_students").insert([{**p, "personal_session_id": s["id"]} for p in personas]).execute()
                    st.success(f"Clase agendada ({franja(inicio)}).")
