from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st
from lib.ui import page_header
from lib.auth import db
from lib.utils import today_cl, DIAS, clp

LIMA = "#8db600"
page_header("Indicadores", "Asistencia, ocupación, alumnos, ingresos y profesores del período elegido")
sb = db()
hoy = today_cl()



def leer_todo(consulta, bloque=1000):
    """Lee todas las filas por partes (Supabase entrega como máximo 1.000 por consulta)."""
    filas, inicio = [], 0
    while True:
        parte = consulta().order("id").range(inicio, inicio + bloque - 1).execute().data or []
        filas += parte
        if len(parte) < bloque:
            return filas
        inicio += bloque


def calcular_renovaciones(planes, hoy, dias=7):
    """Indicador 4. Una fila por plan vencido cuyo plazo para renovar ya terminó.

    Renovado = el mismo alumno inicia otro plan del mismo tipo (Open Box o Personalizado)
    antes del vencimiento o hasta 7 días después. Los planes anulados no cuentan.
    Es la misma regla de la vista reporting.renovaciones que usa Data Studio.
    """
    def tipo(p):
        return "Personalizado" if (p["personal_total"] or 0) > 0 else "Open Box"

    por_alumno = {}
    for p in planes:
        if p["status"] != "cancelled" and p["starts_on"] and p["expires_on"]:
            por_alumno.setdefault((p["student_id"], tipo(p)), []).append(
                (date.fromisoformat(p["starts_on"]), date.fromisoformat(p["expires_on"])))
    filas = []
    for (_, t), lista in por_alumno.items():
        for inicio, vence in lista:
            limite = vence + timedelta(days=dias)
            if limite < hoy:
                filas.append({"vence": vence, "mes": vence.strftime("%Y-%m"), "tipo": t,
                              "renovado": any(inicio < otro <= limite for otro, _ in lista)})
    return pd.DataFrame(filas, columns=["vence", "mes", "tipo", "renovado"])


desde = st.date_input("Período a analizar (desde)", value=hoy - timedelta(days=30))
ses = pd.DataFrame(sb.table("v_sesiones_resumen").select("*").gte("session_date", str(desde)).lte("session_date", str(hoy)).limit(5000).execute().data)

# ---------- KPIs ----------
k = st.columns(4)
activos = sb.table("students").select("id", count="exact").eq("active", True).limit(1).execute().count or 0
vigentes = sb.table("student_plans").select("student_id").eq("status", "active").gte("expires_on", str(hoy)).execute().data
riesgo = sb.table("v_alumnos_riesgo").select("*").order("dias_sin_asistir", desc=True, nullsfirst=True).execute().data
k[0].metric("Alumnos activos", activos)
k[1].metric("Con plan vigente", len({v["student_id"] for v in vigentes}))
k[2].metric("En riesgo (14+ días sin asistir)", len(riesgo))
if not ses.empty:
    ocup = ses["inscritos"].sum() / max(ses["capacity"].sum(), 1)
    k[3].metric("Ocupación de cupos", f"{ocup:.0%}")
else:
    k[3].metric("Ocupación de cupos", "—")

tab1, tab2, tab3, tab4 = st.tabs(["Asistencia y cupos", "Alumnos", "Ingresos", "Profesores"])

with tab1:
    if ses.empty:
        st.info("No hay sesiones en este período.")
    else:
        ses["session_date"] = pd.to_datetime(ses["session_date"])
        ses["dia"] = ses["session_date"].dt.dayofweek.map(lambda d: DIAS[d])
        st.subheader("Asistencia por día")
        por_dia = ses.groupby("session_date")[["inscritos", "presentes"]].sum().rename(columns={"inscritos": "Inscritos", "presentes": "Presentes"})
        st.bar_chart(por_dia, color=["#a9b0b3", LIMA])

        st.subheader("Asistencia por bloque")
        por_bloque = ses.groupby("bloque")[["inscritos", "presentes"]].sum().rename(columns={"inscritos": "Inscritos", "presentes": "Presentes"})
        st.bar_chart(por_bloque, color=["#a9b0b3", LIMA])

        st.subheader("Mapa de ocupación (día de la semana × bloque)")
        mapa = ses.groupby(["dia", "bloque"]).apply(lambda g: g["inscritos"].sum() / max(g["capacity"].sum(), 1), include_groups=False).reset_index(name="ocupacion")
        st.altair_chart(
            alt.Chart(mapa).mark_rect().encode(
                x=alt.X("bloque:N", title="Bloque"), y=alt.Y("dia:N", sort=DIAS, title=None),
                color=alt.Color("ocupacion:Q", scale=alt.Scale(range=["#eef3d0", "#6f8f00"], domain=[0, 1]), title="Ocupación"),
                tooltip=["dia", "bloque", alt.Tooltip("ocupacion:Q", format=".0%")]),
            width="stretch")

        pasadas = ses[ses["session_date"].dt.date < hoy]
        if not pasadas.empty and pasadas["inscritos"].sum() > 0:
            ausencia = 1 - pasadas["presentes"].sum() / pasadas["inscritos"].sum()
            st.metric("No asistieron (inscritos que no llegaron)", f"{ausencia:.0%}")

with tab2:
    st.subheader("Alumnos en riesgo")
    st.caption("Tienen plan vigente pero no asisten hace más de 14 días (o nunca asistieron).")
    if riesgo:
        st.dataframe(pd.DataFrame([{"Alumno": r["nickname"], "Plan": r["plan_name"], "Última asistencia": r["ultima_asistencia"] or "Nunca",
                                    "Días sin asistir": r["dias_sin_asistir"], "Vence": r["expires_on"]} for r in riesgo]), hide_index=True, width="stretch")
    else:
        st.success("Ningún alumno en riesgo.")

    st.subheader("Planes por vencer (14 días)")
    pv = sb.table("student_plans").select("plan_name,expires_on,students(nickname)").eq("status", "active") \
        .gte("expires_on", str(hoy)).lte("expires_on", str(hoy + timedelta(days=14))).order("expires_on").execute().data
    if pv:
        st.dataframe(pd.DataFrame([{"Alumno": r["students"]["nickname"], "Plan": r["plan_name"], "Vence": r["expires_on"]} for r in pv]), hide_index=True, width="stretch")
    else:
        st.caption("Ninguno.")

    st.subheader("Tasa de renovación")
    st.caption("De los planes que vencieron en cada mes, cuántos se renovaron a más tardar 7 días después. "
               "Solo incluye planes cuyo plazo de 7 días ya terminó.")
    ren = calcular_renovaciones(leer_todo(lambda: sb.table("student_plans").select(
        "id,student_id,starts_on,expires_on,status,personal_total")), hoy)
    if ren.empty:
        st.caption("Aún no hay planes vencidos para calcular.")
    else:
        periodo = ren[ren["vence"] >= desde]
        if periodo.empty:
            st.metric("Renovación en el período elegido", "—")
        else:
            st.metric("Renovación en el período elegido", f"{periodo['renovado'].mean():.0%}",
                      help=f"{int(periodo['renovado'].sum())} de {len(periodo)} planes vencidos")
        por_mes = ren.groupby("mes")["renovado"].agg(Vencidos="count", Renovados="sum", tasa="mean").reset_index()
        st.altair_chart(
            alt.Chart(por_mes).mark_bar(color=LIMA).encode(
                x=alt.X("mes:N", title="Mes de vencimiento"),
                y=alt.Y("tasa:Q", title="Renovación", axis=alt.Axis(format="%"), scale=alt.Scale(domain=[0, 1])),
                tooltip=["mes", "Vencidos", "Renovados", alt.Tooltip("tasa:Q", format=".0%", title="Renovación")]),
            width="stretch")

    st.subheader("Clases adeudadas (planes con cupo limitado)")
    pl = sb.table("student_plans").select("plan_name,open_box_total,open_box_used,expires_on,students(nickname)") \
        .eq("status", "active").gte("expires_on", str(hoy)).not_.is_("open_box_total", "null").execute().data
    filas = [r for r in pl if r["open_box_total"] is not None]
    if filas:
        d = pd.DataFrame([{"Alumno": r["students"]["nickname"], "Plan": r["plan_name"], "Restantes": r["open_box_total"] - r["open_box_used"], "Vence": r["expires_on"]} for r in filas])
        st.metric("Clases por usar (total)", int(d["Restantes"].sum()))
        st.dataframe(d.sort_values("Restantes", ascending=False), hide_index=True, width="stretch")

    st.subheader("Aviso: sobre el límite semanal del plan")
    lim = sb.table("v_limite_semanal").select("*").order("semana", desc=True).limit(100).execute().data
    if lim:
        st.dataframe(pd.DataFrame([{"Alumno": r["nickname"], "Semana del": r["semana"], "Reservas": r["reservas"], "Límite": r["weekly_limit"]} for r in lim]), hide_index=True, width="stretch")
    else:
        st.caption("Nadie supera su límite semanal.")

with tab3:
    ing = sb.table("v_ingresos_mensuales").select("*").order("mes").execute().data
    pend = sb.table("payments").select("amount").eq("status", "pending").execute().data
    c = st.columns(2)
    c[0].metric("Por cobrar (pendientes)", clp(sum(p["amount"] for p in pend)))
    if ing:
        df = pd.DataFrame(ing)
        c[1].metric("Ingresos del último mes con pagos", clp(df.iloc[-1]["total"]))
        st.bar_chart(df.set_index("mes")["total"], color=LIMA)
    else:
        st.info("Aún no hay pagos registrados como pagados.")

    st.subheader("Ingresos por servicio extra")
    st.caption("Pagos ya cobrados de servicios fuera del plan, en el período elegido.")
    serv = leer_todo(lambda: sb.table("payments").select(
        "id,amount,paid_at,created_at,service_participants(extra_services(name))")
        .eq("status", "paid").not_.is_("service_participant_id", "null"))
    filas_serv = [{"Servicio": ((p["service_participants"] or {}).get("extra_services") or {}).get("name", "—"),
                   "Monto": p["amount"],
                   "fecha": pd.to_datetime(p["paid_at"] or p["created_at"], utc=True).tz_convert("America/Santiago").date()}
                  for p in serv]
    filas_serv = [f for f in filas_serv if f["fecha"] >= desde]
    if filas_serv:
        por_serv = pd.DataFrame(filas_serv).groupby("Servicio")["Monto"].sum().sort_values(ascending=False)
        st.metric("Total servicios extra", clp(por_serv.sum()))
        st.bar_chart(por_serv, color=LIMA)
    else:
        st.caption("No hay pagos de servicios extra en el período.")

with tab4:
    st.caption("Asistencias registradas por cada profesor en el período. Muestra quién pasó la lista; no se usa para calcular pagos.")
    att = sb.table("attendance").select("recorded_by,profiles(full_name)").eq("status", "present") \
        .gte("recorded_at", str(desde)).limit(10000).execute().data
    if att:
        df = pd.Series([(a["profiles"] or {}).get("full_name", "—") for a in att]).value_counts().rename_axis("Profesor").reset_index(name="Alumnos registrados")
        st.dataframe(df, hide_index=True, width="stretch")
    else:
        st.info("Sin registros en el período.")
