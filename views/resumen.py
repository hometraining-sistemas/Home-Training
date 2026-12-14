from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import streamlit as st
from lib.auth import db, is_admin
from lib.ui import page_header, kpi_row, bloque_row, alerta_row, card
from lib.utils import today_cl, hhmm, fecha_larga, fecha_corta, secreto
from lib.resumen_dia import CSS as DIA_CSS, bloque_desplegable, clase_desplegable, clases_del_dia, inscritos_por_bloque

sb = db()
hoy = today_cl()
mes_ini = hoy.replace(day=1)


admin = is_admin()
with st.container(key="resumen_head"):
    c1, c2, c3 = st.columns([4, 1.6, 1.9] if admin else [4, 1.6, 0.01], vertical_alignment="center")
    with c1:
        page_header("Resumen", f"{fecha_larga(hoy)} · Estado general del gimnasio")
    with c2:
        if st.button("Pasar asistencia", type="primary", icon=":material/fact_check:", width="stretch", key="r_asis"):
            st.switch_page("views/asistencia.py")
    if admin:
        with c3:
            if st.button("Inscripciones WhatsApp", icon=":material/chat:", width="stretch", key="r_wsp"):
                st.switch_page("views/inscripciones.py")

# ---- Indicadores ----
# Los builders se crean en el hilo de Streamlit; los workers solo hacen HTTP.
consultas = [
    sb.table("students").select("id", count="exact").eq("active", True).limit(1),
    sb.table("students").select("id", count="exact").eq("active", True).gte("created_at", str(mes_ini)).limit(1),
    sb.table("student_plans").select("id", count="exact").eq("status", "active")
        .gte("expires_on", str(hoy)).lte("expires_on", str(hoy + timedelta(days=7))).limit(1),
    sb.table("v_sesiones_resumen").select("inscritos,presentes").gte("session_date", str(mes_ini)).lte("session_date", str(hoy)),
    sb.table("v_sesiones_resumen").select("session_id,bloque,start_time,capacity,teacher_id,inscritos,presentes")
        .eq("session_date", str(hoy)).order("start_time"),
    sb.table("profiles").select("id,full_name"),
    sb.table("blocks").select("id,name,start_time,end_time"),
]
if admin:
    consultas.append(sb.table("student_plans").select("plan_name,expires_on,open_box_total,open_box_used,students(nickname,full_name)")
        .eq("status", "active").gte("expires_on", str(hoy - timedelta(days=14)))
        .lte("expires_on", str(hoy + timedelta(days=7))).order("expires_on").limit(6))
with ThreadPoolExecutor(max_workers=4) as pool:
    resultados = list(pool.map(lambda q: q.execute(), consultas))
activos, nuevos, por_vencer = [r.count or 0 for r in resultados[:3]]
mes, dia = resultados[3].data, resultados[4].data
ins_mes = sum(x["inscritos"] for x in mes)
pres_mes = sum(x["presentes"] for x in mes)
pct = f"{round(100 * pres_mes / ins_mes)}%" if ins_mes else "—"
cupos = sum(x["capacity"] for x in dia)
ocup = sum(x["inscritos"] for x in dia)

kpi_row([
    ("Alumnos activos", activos, f"+{nuevos} este mes" if nuevos else "Sin altas este mes", "ok" if nuevos else ""),
    ("Planes por vencer", por_vencer, "en los próximos 7 días", "warn" if por_vencer else ""),
    ("Asistencia del mes", pct, f"{mes_ini.strftime('%m/%Y')} · {pres_mes} de {ins_mes} inscritos" if ins_mes else "Sin sesiones registradas", ""),
    ("Cupos ocupados hoy", f"{ocup}/{cupos}", f"{len(dia)} bloques programados", ""),
])

# ---- Bloques de hoy y planes por vencer ----
profs = {p["id"]: p["full_name"] for p in resultados[5].data}
fin = {b["id"]: b for b in resultados[6].data}
horas = {(b["name"], str(b["start_time"])): hhmm(b["end_time"]) for b in fin.values()}
nombres_bloque = inscritos_por_bloque(sb, [x["session_id"] for x in dia])
st.markdown(DIA_CSS, unsafe_allow_html=True)
filas = ""
for x in dia:
    prof = profs.get(x["teacher_id"])
    detalle = f"{hhmm(x['start_time'])} - {horas.get((x['bloque'], str(x['start_time'])), '')}" + (f" · Prof. {prof}" if prof else "")
    filas += bloque_desplegable(x["bloque"], f"Bloque {x['bloque']}", detalle, nombres_bloque.get(x["session_id"], []), int(x["capacity"]))
if filas:
    filas = '<div class="ht-empty" style="padding:0 0 4px">Toca un bloque para ver a los inscritos.</div>' + filas
else:
    filas = '<div class="ht-empty">Hoy no hay bloques (domingo cerrado o sin sesiones generadas).</div>'
izq = card("Bloques de hoy", filas)

der = ""
if is_admin():
    r = resultados[7].data
    cuerpo = ""
    for x in r:
        al = x["students"]
        quedan = None if x["open_box_total"] is None else max(0, x["open_box_total"] - x["open_box_used"])
        vencido = str(x["expires_on"]) < str(hoy)
        txt = ("Sin sesiones" if quedan == 0 else "" if quedan is None else f"Quedan {quedan} sesiones")
        txt = (txt + " · " if txt else "") + (f"venció {fecha_corta(x['expires_on'])}" if vencido else f"vence {fecha_corta(x['expires_on'])}")
        cuerpo += alerta_row(al["nickname"] or al["full_name"], txt, "Vencido" if vencido else "Por vencer", "bad" if vencido else "warn")
    if not cuerpo:
        cuerpo = '<div class="ht-empty">Ningún plan vence en los próximos 7 días.</div>'
    der = card("Planes por vencer", cuerpo)

st.markdown(f'<div class="ht-two">{izq}{der}</div>' if der else izq, unsafe_allow_html=True)

# ---- Clases personalizadas y servicios extra de hoy ----
try:
    personales, extras = clases_del_dia(sb, hoy, profs)
except Exception:
    personales = extras = None
if personales is None:
    otras = card("Clases personalizadas y servicios extra de hoy",
                 '<div class="ht-empty">No se pudieron cargar. Recarga la página para intentarlo de nuevo.</div>')
else:
    cuerpo_p = "".join(clase_desplegable(c["hora"], c["titulo"], c["profesor"], c["nombres"], "alumno") for c in personales) \
        or '<div class="ht-empty">No hay clases personalizadas hoy.</div>'
    cuerpo_s = "".join(clase_desplegable(c["hora"], c["titulo"], c["profesor"], c["nombres"]) for c in extras) \
        or '<div class="ht-empty">No hay servicios extra hoy.</div>'
    otras = f'<div class="ht-cards2">{card("Clases personalizadas de hoy", cuerpo_p)}{card("Servicios extra de hoy", cuerpo_s)}</div>'
st.markdown(otras, unsafe_allow_html=True)

# ---- Franja de Data Studio ----
if is_admin():
    url = secreto("DASHBOARD_URL")
    boton = f'<a class="ht-btn" href="{url}" target="_blank" rel="noopener">Abrir dashboard</a>' if url else ""
    st.markdown(
        '<div class="ht-strip"><div class="ht-info"><b>Indicadores de gestión en Data Studio</b><br>'
        '<span>Asistencia por bloque, ocupación por horario y renovaciones, alimentados desde la misma base de datos.</span></div>'
        f'{boton}</div>', unsafe_allow_html=True)
