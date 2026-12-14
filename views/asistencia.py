"""Asistencia.

Administrador: «Registro de asistencia» (todas las clases del mes, quién las registró y cuáles faltan).
Profesor: «Mis clases» (clases del día, open box y personalizadas) y el detalle para pasar asistencia.
Ambos usan la misma pantalla de detalle (Asistió / No asistió por alumno).
"""
from datetime import date, datetime, time, timedelta
from html import escape

import pandas as pd
import streamlit as st
from lib.excel_export import excel_book, local_datetime

from lib.auth import db, is_admin, current_profile
from lib.ui import page_header
from lib.utils import TZ, DIAS, MESES, today_cl, hhmm, fecha_larga

sb = db()
admin = is_admin()
perfil = current_profile()
me = perfil["id"]
hoy = today_cl()
ahora = datetime.now(TZ)

OPC = ["Asistió", "No asistió"]


def _h(s) -> str:
    return escape(str(s if s is not None else ""))


CSS = """
<style>
.ht-kpis.k3 { grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); }
.ht-th { font-size: 11px; font-weight: 600; letter-spacing: 0.04em; color: var(--muted); text-transform: uppercase; }
.ht-td { font-size: 14px; color: var(--text); }
.ht-badge.mute { background: var(--track); color: var(--muted); }
.ht-badge.sm { font-size: 11px; padding: 3px 9px; }
.ht-pill-tipo { padding: 3px 10px; border-radius: 99px; font-size: 11px; font-weight: 600; background: var(--track); color: var(--muted); }
.ht-pill-tipo.open { background: var(--lime-bg); color: var(--lime-text); }

/* Lista de clases (profesor) */
[class*="st-key-clase_"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 6px 20px; }
[class*="st-key-clase_"] [data-testid="stHorizontalBlock"] { align-items: center; }
.ht-hora { font-size: 20px; font-weight: 700; color: var(--text); line-height: 1.1; }
.ht-hora small { display: block; font-size: 13px; font-weight: 400; color: var(--muted); margin-top: 2px; }
.ht-clase .a { display: flex; align-items: center; gap: 10px; font-size: 16px; font-weight: 700; color: var(--text); flex-wrap: wrap; }
.ht-clase .b { font-size: 13px; color: var(--muted); margin-top: 4px; }
.ht-nota { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 16px 20px; color: var(--muted); font-size: 13px; margin-top: 16px; }

/* Tabla de registro (administrador) */
.st-key-tabla_asis { background: var(--card); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; gap: 0 !important; }
.st-key-tabla_asis [data-testid="stVerticalBlock"] { gap: 0 !important; }
.st-key-tabla_asis [data-testid="stHorizontalBlock"] { padding: 12px 20px; border-top: 1px solid var(--line); align-items: center; gap: 8px; }
.st-key-th_asis [data-testid="stHorizontalBlock"] { background: var(--track) !important; border-top: 0 !important; padding: 10px 20px !important; }
.st-key-tabla_asis button p { font-size: 13px !important; }
[class*="st-key-ver_"] button, [class*="st-key-ver_"] button p { color: var(--lime-text) !important; }
.ht-warnbox { background: var(--amber-bg); border: 1px solid var(--amber-line); border-radius: 12px; padding: 12px 14px; color: var(--amber); font-size: 13px; margin-top: 14px; }
.ht-okbox { background: var(--green-bg); border-radius: 12px; padding: 12px 14px; color: var(--green); font-size: 13px; margin-top: 14px; }
.ht-kv { padding: 6px 0; } .ht-kv .k { font-size: 10px; font-weight: 600; letter-spacing: 0.04em; color: var(--muted); text-transform: uppercase; } .ht-kv .v { font-size: 14px; color: var(--text); margin-top: 2px; }
.ht-infobox { background: var(--bg); border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; color: var(--muted); font-size: 12px; margin-top: 12px; }
.ht-prof { display: flex; justify-content: space-between; font-size: 14px; color: var(--text); padding: 8px 0; border-top: 1px solid var(--line); }
.ht-prof:first-of-type { border-top: 0; } .ht-prof span { color: var(--muted); }

/* Detalle: pasar asistencia */
.st-key-insc_card { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
.st-key-insc_card [data-testid="stHorizontalBlock"] { align-items: center; }
.ht-alu { display: flex; align-items: center; gap: 12px; }
.ht-alu .ht-info .a { white-space: normal; }
[class*="st-key-fila_"] { border-top: 1px solid var(--line); padding-top: 8px; }
[class*="st-key-pa_"] [data-testid="stPills"], [class*="st-key-pa_"] [data-testid="stButtonGroup"] { justify-content: flex-end; }
[class*="st-key-pa_"] button { border-radius: 99px; min-height: 34px; padding: 4px 14px; }
@media (max-width: 640px) {
  .ht-kpis.k3 { grid-template-columns: repeat(auto-fit, minmax(min(100%, 150px), 1fr)); }
  .ht-hora { font-size: 17px; }
  [class*="st-key-clase_"] { padding: 10px 14px; }
  [class*="st-key-pa_"] [data-testid="stButtonGroup"] { justify-content: flex-start; }
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------- datos
def _lotes(tabla, cols, campo, ids, extra=None, tam=50):
    """Consulta por lotes de ids (evita URLs enormes y el tope de 1000 filas)."""
    out = []
    for i in range(0, len(ids), tam):
        q = sb.table(tabla).select(cols).in_(campo, ids[i:i + tam])
        if extra:
            q = extra(q)
        out += q.execute().data
    return out


def nombres_profes() -> dict:
    return {p["id"]: p["full_name"] for p in sb.table("profiles").select("id,full_name").execute().data}


def _dt(d: date, t: str) -> datetime:
    return datetime.combine(d, time.fromisoformat(str(t)[:8]), TZ)


def cargar_rango(d1: date, d2: date) -> list[dict]:
    """Clases open box y personalizadas entre dos fechas (incluidas) con su estado de registro."""
    prof = nombres_profes()
    items = []
    ses = sb.table("block_sessions").select("id,session_date,capacity,teacher_id,blocks(name,start_time,end_time)") \
        .eq("status", "scheduled").gte("session_date", str(d1)).lte("session_date", str(d2)).execute().data
    ids = [s["id"] for s in ses]
    insc, att = {}, {}
    for e in _lotes("enrollments", "block_session_id", "block_session_id", ids, lambda q: q.eq("status", "enrolled")):
        insc[e["block_session_id"]] = insc.get(e["block_session_id"], 0) + 1
    for a in _lotes("attendance", "block_session_id,status,recorded_by,recorded_at", "block_session_id", ids):
        att.setdefault(a["block_session_id"], []).append(a)
    for s in ses:
        b, d = s["blocks"], date.fromisoformat(s["session_date"])
        filas = att.get(s["id"], [])
        items.append({
            "tipo": "open", "id": s["id"], "ini": _dt(d, b["start_time"]), "fin": _dt(d, b["end_time"]),
            "titulo": f"Bloque {b['name']}", "profesor": prof.get(s["teacher_id"], "—"), "pid": s["teacher_id"],
            "total": insc.get(s["id"], 0), "registrados": len(filas),
            "asistieron": sum(1 for a in filas if a["status"] == "present"),
            "por": prof.get(filas[0]["recorded_by"], "—") if filas else "",
            "hora_reg": max(a["recorded_at"] for a in filas) if filas else None,
        })
    ps = sb.table("personal_sessions").select(
        "id,teacher_id,starts_at,duration_min,status,personal_session_students(id,external_name,attended,recorded_by,recorded_at,students(nickname,full_name))") \
        .neq("status", "cancelled") \
        .gte("starts_at", datetime.combine(d1, time.min, TZ).isoformat()) \
        .lte("starts_at", datetime.combine(d2, time.max, TZ).isoformat()).order("starts_at").execute().data
    for p in ps:
        ini = pd.to_datetime(p["starts_at"]).tz_convert(TZ).to_pydatetime()
        al = p["personal_session_students"]
        hechos = [x for x in al if x["attended"] is not None]
        nombres = [(x["students"]["nickname"] if x["students"] else f"{x['external_name']} (externo)") for x in al]
        items.append({
            "tipo": "pers", "id": p["id"], "ini": ini, "fin": ini + timedelta(minutes=p["duration_min"]),
            "titulo": "Clase personalizada", "profesor": prof.get(p["teacher_id"], "—"), "pid": p["teacher_id"],
            "total": len(al), "registrados": len(hechos), "asistieron": sum(1 for x in al if x["attended"]),
            "por": prof.get(hechos[0]["recorded_by"], "—") if hechos else "",
            "hora_reg": max(x["recorded_at"] for x in hechos if x["recorded_at"]) if hechos and any(x["recorded_at"] for x in hechos) else None,
            "nombres": nombres,
        })
    items.sort(key=lambda x: x["ini"])
    return items


def estado(it: dict) -> str:
    """Registrada, Pendiente (hoy, ya empezó), Programada (aún no empieza), Sin registrar (día pasado) o Sin inscritos."""
    if it["total"] and it["registrados"] >= it["total"]:
        return "Registrada"
    if not it["total"]:
        return "Sin inscritos"
    if it["ini"] > ahora:
        return "Programada"
    return "Pendiente" if it["ini"].date() == hoy else "Sin registrar"


BADGE = {"Registrada": "ok", "Pendiente": "warn", "Sin registrar": "warn", "Programada": "mute", "Sin inscritos": "mute"}


def hora_txt(ts) -> str:
    return pd.to_datetime(ts).tz_convert(TZ).strftime("%H:%M") if ts else ""


# ---------------------------------------------------------------- navegación interna
def _abrir(tipo, id_, fecha):
    st.session_state["asis_det"] = {"tipo": tipo, "id": id_, "fecha": str(fecha)}


def _volver():
    st.session_state.pop("asis_det", None)


def boton_abrir(it, etiqueta, key, primario=False):
    st.button(etiqueta, key=key, type="primary" if primario else "secondary", width="stretch",
              on_click=_abrir, args=(it["tipo"], it["id"], it["ini"].date()))


# ---------------------------------------------------------------- profesor: mis clases
def vista_profesor():
    fecha = st.session_state.get("asis_fecha", hoy)
    es_hoy = fecha == hoy
    page_header("Mis clases de hoy" if es_hoy else "Mis clases", fecha_larga(fecha) + " · Todas las clases del día: open box y personalizadas de todos los profesores")
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))
    c1, _ = st.columns([1, 3])
    fecha = c1.date_input("Fecha", value=fecha, key="asis_fecha", format="DD/MM/YYYY")
    items = cargar_rango(fecha, fecha)
    est = [estado(i) for i in items]
    regs, pend = est.count("Registrada"), sum(1 for e in est if e in ("Pendiente", "Sin registrar"))
    st.markdown(
        '<div class="ht-kpis k3">'
        f'<div class="ht-kpi"><div class="l">Clases {"hoy" if es_hoy else "del día"}</div><div class="v">{len(items)}</div></div>'
        f'<div class="ht-kpi"><div class="l">Registradas</div><div class="v" style="color:var(--green)">{regs}</div></div>'
        f'<div class="ht-kpi"><div class="l">Pendientes</div><div class="v" style="color:var(--amber)">{pend}</div></div></div>',
        unsafe_allow_html=True)
    if not items:
        st.info("No hay clases para esta fecha (domingo cerrado, o aún no se generaron las sesiones).")
    for it, e in zip(items, est):
        if it["tipo"] == "open":
            tipo = '<span class="ht-pill-tipo open">Open box</span>'
            det = f"{it['total']} inscritos · a cargo: {_h(it['profesor'])}"
        else:
            tipo = '<span class="ht-pill-tipo">Personalizada</span>'
            n = it["total"]
            det = f"{n} alumno{'s' if n != 1 else ''} · {_h(', '.join(it['nombres']))}"
        badge = f'<span class="ht-badge {BADGE[e]}">{"Registrada " + hora_txt(it["hora_reg"]) if e == "Registrada" and it["hora_reg"] else e}</span>'
        with st.container(key=f"clase_{it['tipo']}_{it['id']}"):
            a, b, c, d = st.columns([1.1, 4, 1.5, 1.6])
            a.markdown(f'<div class="ht-hora">{it["ini"]:%H:%M}<small>{it["fin"]:%H:%M}</small></div>', unsafe_allow_html=True)
            b.markdown(f'<div class="ht-clase"><div class="a">{_h(it["titulo"])} {tipo}</div><div class="b">{det}</div></div>', unsafe_allow_html=True)
            c.markdown(badge, unsafe_allow_html=True)
            with d:
                if e == "Registrada":
                    boton_abrir(it, "Ver registro", f"abrir_{it['tipo']}_{it['id']}")
                else:
                    boton_abrir(it, "Pasar asistencia", f"abrir_{it['tipo']}_{it['id']}", primario=e in ("Pendiente", "Sin registrar"))
    st.markdown('<div class="ht-nota">ⓘ Puedes pasar asistencia en cualquier clase, open box o personalizada. Cada asistencia queda registrada a tu nombre.</div>',
                unsafe_allow_html=True)


# ---------------------------------------------------------------- administrador: registro
def vista_admin():
    page_header("Registro de asistencia", "Qué clases se registraron, quién las registró y cuáles faltan por completar")
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))
    meses = []
    y, m = hoy.year, hoy.month
    for _ in range(12):
        meses.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    prof = nombres_profes()
    f1, f2, f3, _ = st.columns([1.2, 1.4, 1.2, 1.6])
    ym = f1.selectbox("Mes", meses, format_func=lambda x: f"{MESES[x[1] - 1].capitalize()} {x[0]}", key="asis_mes")
    sel_prof = f2.selectbox("Profesor", ["Todos"] + sorted(set(prof.values())), key="asis_prof")
    sel_tipo = f3.selectbox("Tipo de clase", ["Todos", "Open box", "Personalizada"], key="asis_tipo")

    d1 = date(ym[0], ym[1], 1)
    d2 = (date(ym[0] + (ym[1] == 12), ym[1] % 12 + 1, 1) - timedelta(days=1))
    d2 = min(d2, hoy)                                    # solo clases que ya empezaron o son de hoy
    items = cargar_rango(d1, d2) if d1 <= d2 else []
    items = [i for i in items if i["ini"] <= ahora or i["ini"].date() == hoy]
    if sel_prof != "Todos":
        items = [i for i in items if i["profesor"] == sel_prof]
    if sel_tipo != "Todos":
        items = [i for i in items if i["tipo"] == ("open" if sel_tipo == "Open box" else "pers")]
    est = {(i["tipo"], i["id"]): estado(i) for i in items}
    items.sort(key=lambda x: x["ini"], reverse=True)

    izq, der = st.columns([2.7, 1])
    with izq:
        estados = st.pills("Estado", ["Todas", "Sin registrar", "Registradas"], default="Todas", key="asis_estado", label_visibility="collapsed")
        vis = items
        if estados == "Sin registrar":
            vis = [i for i in items if est[(i["tipo"], i["id"])] in ("Pendiente", "Sin registrar")]
        elif estados == "Registradas":
            vis = [i for i in items if est[(i["tipo"], i["id"])] == "Registrada"]
        W = [1.1, 2.1, 1.6, 0.8, 1.6, 1.3, 0.8]
        if not vis:
            st.info("No hay clases con estos filtros.")
        else:
            tope = st.session_state.get("asis_n", 25)
            with st.container(key="tabla_asis"):
                with st.container(key="th_asis"):
                    for col, t in zip(st.columns(W), ["Fecha", "Clase", "Profesor", "Asist.", "Registrada por", "Estado", ""]):
                        col.markdown(f'<div class="ht-th">{t}</div>', unsafe_allow_html=True)
                for it in vis[:tope]:
                    e = est[(it["tipo"], it["id"])]
                    cols = st.columns(W)
                    cols[0].markdown(f'<div class="ht-td">{DIAS[it["ini"].weekday()]} {it["ini"]:%d} {MESES[it["ini"].month - 1][:3]}<br><span style="color:var(--muted);font-size:12px">{it["ini"]:%H:%M}</span></div>', unsafe_allow_html=True)
                    cols[1].markdown(f'<div class="ht-td">{_h(it["titulo"])}<br><span style="color:var(--muted);font-size:12px">{"Open box" if it["tipo"] == "open" else "Personalizada"}</span></div>', unsafe_allow_html=True)
                    cols[2].markdown(f'<div class="ht-td">{_h(it["profesor"])}</div>', unsafe_allow_html=True)
                    cols[3].markdown(f'<div class="ht-td">{it["asistieron"]}/{it["total"]}</div>' if it["registrados"] else '<div class="ht-td" style="color:var(--muted)">—</div>', unsafe_allow_html=True)
                    cols[4].markdown(f'<div class="ht-td">{_h(it["por"]) or "—"}</div>', unsafe_allow_html=True)
                    cols[5].markdown(f'<span class="ht-badge {BADGE[e]}">{e}</span>', unsafe_allow_html=True)
                    with cols[6]:
                        st.button("Ver", key=f"ver_{it['tipo']}_{it['id']}", type="tertiary",
                                  on_click=_abrir, args=(it["tipo"], it["id"], it["ini"].date()))
            if len(vis) > tope:
                st.button(f"Mostrar más ({len(vis) - tope} restantes)", key="asis_mas",
                          on_click=lambda: st.session_state.update(asis_n=tope + 25))
    with der:
        por_prof = {}
        for i in items:
            r = por_prof.setdefault(i["profesor"], [0, 0])
            r[1] += 1
            r[0] += est[(i["tipo"], i["id"])] == "Registrada"
        filas = "".join(f'<div class="ht-prof"><b style="font-weight:600">{_h(n)}</b><span>{r[0]} de {r[1]} registradas</span></div>'
                        for n, r in sorted(por_prof.items())) or '<div class="ht-empty">Sin clases en el período.</div>'
        faltan = sum(1 for e in est.values() if e in ("Pendiente", "Sin registrar"))
        aviso = (f'<div class="ht-warnbox">{faltan} clase{"s" if faltan != 1 else ""} sin registrar. '
                 f'Pídele al profesor que la complete antes de calcular el pago.</div>' if faltan
                 else '<div class="ht-okbox">Todas las clases del período están registradas.</div>')
        st.markdown(f'<div class="ht-card"><div class="ht-card-h"><b>Clases registradas · {MESES[ym[1] - 1]}</b></div>{filas}{aviso}</div>', unsafe_allow_html=True)
        if items:
            st.markdown('<div style="height:4px"></div>', unsafe_allow_html=True)
            clave_x = (ym, sel_prof, sel_tipo, len(items), sum(i["registrados"] for i in items))
            if st.button("Preparar planilla Excel", icon=":material/table_view:", width="stretch", key="asis_xl"):
                with st.spinner("Armando la planilla…"):
                    st.session_state["asis_xlsx"] = (clave_x, planilla_excel(items, est))
            xl = st.session_state.get("asis_xlsx")
            if xl and xl[0] == clave_x:
                st.download_button("Descargar Excel", xl[1], file_name=f"asistencia_{ym[0]}-{ym[1]:02d}.xlsx",
                                   mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                   icon=":material/download:", type="primary", width="stretch", key="asis_dl")
                st.caption("Incluye el detalle de cada alumno: si asistió, no asistió o quedó sin marcar.")


def detalle_alumnos(items: list[dict]) -> pd.DataFrame:
    """Una fila por alumno y clase: asistió / no asistió / sin marcar / cancelada."""
    prof = nombres_profes()
    por_id = {i["id"]: i for i in items}
    filas = []
    ids = [i["id"] for i in items if i["tipo"] == "open"]
    enr = _lotes("enrollments", "block_session_id,student_id,source,status,students(full_name,nickname)", "block_session_id", ids)
    att = {(a["block_session_id"], a["student_id"]): a for a in
           _lotes("attendance", "block_session_id,student_id,status,recorded_by,recorded_at", "block_session_id", ids)}
    origen = {"whatsapp": "Lista de WhatsApp", "manual": "Manual (administrador)", "teacher": "Agregado en sitio por el profesor"}
    for e in enr:
        it = por_id.get(e["block_session_id"])
        if not it:
            continue
        a = att.get((e["block_session_id"], e["student_id"]))
        if e["status"] == "cancelled":
            estado = "Inscripción cancelada"
        elif a:
            estado = "Asistió" if a["status"] == "present" else "No asistió"
        else:
            estado = "Sin marcar"
        filas.append((it["ini"], e["students"]["full_name"], {
            "Fecha": it["ini"].date(), "Hora": it["ini"].time(), "Clase": it["titulo"], "Tipo": "Open box",
            "Profesor de la clase": it["profesor"], "Alumno": e["students"]["full_name"], "Apodo": e["students"]["nickname"],
            "Asistencia": estado, "Registrada por": prof.get(a["recorded_by"], "") if a else "",
            "Registrada el": local_datetime(a["recorded_at"]) if a else None,
            "Cómo se inscribió": origen.get(e["source"], e["source"])}))
    pids = [i["id"] for i in items if i["tipo"] == "pers"]
    for r in _lotes("personal_session_students", "personal_session_id,external_name,attended,recorded_by,recorded_at,students(full_name,nickname)", "personal_session_id", pids):
        it = por_id.get(r["personal_session_id"])
        if not it:
            continue
        nombre = r["students"]["full_name"] if r["students"] else f"{r['external_name']} (externo)"
        filas.append((it["ini"], nombre, {
            "Fecha": it["ini"].date(), "Hora": it["ini"].time(), "Clase": it["titulo"], "Tipo": "Personalizada",
            "Profesor de la clase": it["profesor"], "Alumno": nombre, "Apodo": r["students"]["nickname"] if r["students"] else "",
            "Asistencia": "Sin marcar" if r["attended"] is None else ("Asistió" if r["attended"] else "No asistió"),
            "Registrada por": prof.get(r["recorded_by"], "") if r["recorded_by"] else "",
            "Registrada el": local_datetime(r["recorded_at"]) if r["recorded_at"] else None,
            "Cómo se inscribió": "Agendada por el administrador"}))
    filas.sort(key=lambda x: (x[0], x[1].lower()))
    cols = ["Fecha", "Hora", "Clase", "Tipo", "Profesor de la clase", "Alumno", "Apodo", "Asistencia", "Registrada por", "Registrada el", "Cómo se inscribió"]
    return pd.DataFrame([f[2] for f in filas], columns=cols)


def planilla_excel(items: list[dict], est: dict) -> bytes:
    """Libro de Excel con tres hojas: detalle por alumno, resumen por alumno y resumen por clase."""
    det = detalle_alumnos(items)
    por_alumno = pd.DataFrame(columns=["Alumno", "Clases con asistencia", "Faltas", "Sin marcar", "Inscripciones canceladas", "% de asistencia"])
    if not det.empty:
        g = det.groupby("Alumno")["Asistencia"]
        por_alumno = pd.DataFrame({
            "Clases con asistencia": g.apply(lambda x: (x == "Asistió").sum()),
            "Faltas": g.apply(lambda x: (x == "No asistió").sum()),
            "Sin marcar": g.apply(lambda x: (x == "Sin marcar").sum()),
            "Inscripciones canceladas": g.apply(lambda x: (x == "Inscripción cancelada").sum()),
        })
        marcadas = por_alumno["Clases con asistencia"] + por_alumno["Faltas"]
        por_alumno["% de asistencia"] = (100 * por_alumno["Clases con asistencia"] / marcadas.where(marcadas > 0)).round(0).map(lambda v: "" if pd.isna(v) else f"{int(v)}%")
        por_alumno = por_alumno.reset_index().sort_values("Alumno")
    resumen = pd.DataFrame([{
        "Fecha": i["ini"].date(), "Hora": i["ini"].time(), "Clase": i["titulo"],
        "Tipo": "Open box" if i["tipo"] == "open" else "Personalizada", "Profesor": i["profesor"],
        "Inscritos": i["total"], "Asistieron": i["asistieron"], "Faltaron": i["registrados"] - i["asistieron"],
        "Registrada por": i["por"], "Estado": est[(i["tipo"], i["id"])]} for i in sorted(items, key=lambda x: x["ini"])])
    return excel_book({"Detalle por alumno": det, "Resumen por alumno": por_alumno, "Resumen por clase": resumen})


# ---------------------------------------------------------------- detalle: pasar asistencia
def plan_txt(plan) -> tuple[str, bool]:
    """(texto, vigente). Resume el plan vigente del alumno."""
    if not plan:
        return "Sin plan vigente", False
    tot, usado = plan["open_box_total"], plan["open_box_used"]
    if tot is None:
        return f"{plan['plan_name']} · sesiones ilimitadas", True
    rest = tot - usado
    return f"{plan['plan_name']} · {rest} " + ("sesión restante" if rest == 1 else "sesiones restantes"), rest > 0


def planes_vigentes(ids, fecha: date) -> dict:
    if not ids:
        return {}
    filas = _lotes("student_plans", "student_id,plan_name,open_box_total,open_box_used,expires_on,starts_on,status", "student_id", ids,
                   lambda q: q.eq("status", "active"))
    out = {}
    for p in sorted(filas, key=lambda x: x["expires_on"], reverse=True):
        if p["starts_on"] <= str(fecha) <= p["expires_on"]:
            out[p["student_id"]] = p
    return out


def css_pills(claves):
    """Colorea cada par de botones según lo marcado (verde = asistió, rojo = no asistió)."""
    reglas = []
    for k in claves:
        v = st.session_state.get(k)
        if v == "Asistió":
            reglas.append(f'.st-key-{k} button[data-variant="pills"][aria-checked="true"] {{ background: var(--green-bg) !important; border-color: var(--green) !important; color: var(--green) !important; }}')
        elif v == "No asistió":
            reglas.append(f'.st-key-{k} button[data-variant="pills"][aria-checked="true"] {{ background: var(--red-bg) !important; border-color: var(--red) !important; color: var(--red) !important; }}')
    if reglas:
        st.markdown("<style>" + "".join(reglas) + "</style>", unsafe_allow_html=True)


def encabezado(titulo, subtitulo, guardar_ok: bool, texto_guardar="Guardar asistencia"):
    c1, c2, c3 = st.columns([5, 1.1, 2])
    c1.markdown(f'<div class="ht-head"><div><h1 class="ht-title">{_h(titulo)}</h1><div class="ht-sub">{_h(subtitulo)}</div></div></div>', unsafe_allow_html=True)
    c2.button("Volver", key="as_volver", width="stretch", on_click=_volver)
    return c3.button(texto_guardar, key="as_guardar", type="primary", icon=":material/check:", width="stretch", disabled=not guardar_ok)


def detalle_open(ses_id: str):
    s = sb.table("block_sessions").select("id,session_date,capacity,teacher_id,blocks(name,start_time,end_time)").eq("id", ses_id).execute().data[0]
    b, d = s["blocks"], date.fromisoformat(s["session_date"])
    prof = nombres_profes()
    insc = sb.table("enrollments").select("id,student_id,source,students(full_name,nickname)") \
        .eq("block_session_id", ses_id).eq("status", "enrolled").execute().data
    insc.sort(key=lambda r: r["students"]["full_name"])
    att = {a["student_id"]: a for a in sb.table("attendance").select("student_id,status,recorded_by,recorded_at").eq("block_session_id", ses_id).execute().data}
    planes = planes_vigentes([i["student_id"] for i in insc], d)

    def clave(sid):
        return f"pa_{ses_id}_{sid}"

    for i in insc:
        a = att.get(i["student_id"])
        if clave(i["student_id"]) not in st.session_state:
            st.session_state[clave(i["student_id"])] = None if not a else ("Asistió" if a["status"] == "present" else "No asistió")
    bloqueado = lambda sid: sid in att and not admin          # el profesor no corrige lo ya guardado (lo corrige el administrador)

    nuevos = [i["student_id"] for i in insc if st.session_state.get(clave(i["student_id"])) in OPC and not bloqueado(i["student_id"])
              and (i["student_id"] not in att or (att[i["student_id"]]["status"] == "present") != (st.session_state[clave(i["student_id"])] == "Asistió"))]
    sub = f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1][:3]} {d.year} · {hhmm(b['start_time'])} - {hhmm(b['end_time'])} · Open box"
    if encabezado(f"Bloque {b['name']}", sub, bool(nuevos)):
        filas = []
        for sid in nuevos:
            v = st.session_state[clave(sid)] == "Asistió"
            if sid in att:
                sb.table("attendance").update({"status": "present" if v else "absent"}).eq("block_session_id", ses_id).eq("student_id", sid).execute()
            else:
                filas.append({"block_session_id": ses_id, "student_id": sid, "status": "present" if v else "absent", "recorded_by": me})
        if filas:
            sb.table("attendance").insert(filas).execute()
        st.session_state["_flash"] = f"Asistencia guardada ({len(nuevos)} alumno{'s' if len(nuevos) != 1 else ''})."
        st.rerun()
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))

    izq, der = st.columns([2.3, 1])
    claves = []
    with izq:
        with st.container(key="insc_card"):
            h1, h2 = st.columns([1.2, 1.8])
            h1.markdown(f'<div class="ht-card-h"><b>Inscritos ({len(insc)})</b></div>', unsafe_allow_html=True)
            if h2.button("Agregar alumno que no se anotó", key="as_agregar", icon=":material/add:", width="stretch"):
                dlg_agregar(ses_id, d, s["capacity"], len(insc))
            libres = [i["student_id"] for i in insc if not bloqueado(i["student_id"])]
            if libres:
                st.button("Marcar todos como «Asistió»", key="as_todos", type="tertiary",
                          on_click=lambda: [st.session_state.__setitem__(clave(x), "Asistió") for x in libres if st.session_state.get(clave(x)) is None])
            if not insc:
                st.markdown('<div class="ht-empty">Nadie se inscribió en este bloque. Puedes agregar alumnos que llegaron sin anotarse.</div>', unsafe_allow_html=True)
            for i in insc:
                sid, al = i["student_id"], i["students"]
                txt, ok = plan_txt(planes.get(sid))
                extra = ' <span class="ht-badge info sm">Agregado en sitio</span>' if i["source"] == "teacher" else ""
                with st.container(key=f"fila_{sid}"):
                    c1, c2 = st.columns([1.5, 1.3])
                    c1.markdown(f'<div class="ht-alu"><div class="ht-avatar">{_h(al["nickname"][:1].upper())}</div>'
                                f'<div class="ht-info"><div class="a">{_h(al["full_name"])}{extra}</div><div class="b" style="{"" if ok else "color:var(--amber)"}">{_h(txt)}</div></div></div>',
                                unsafe_allow_html=True)
                    with c2:
                        st.pills("Asistencia", OPC, key=clave(sid), label_visibility="collapsed", disabled=bloqueado(sid))
                    claves.append(clave(sid))
    css_pills(claves)
    with der:
        reg = [att[i["student_id"]] for i in insc if i["student_id"] in att]
        quien = prof.get(reg[0]["recorded_by"], "—") if reg else perfil["full_name"]
        cuando = (pd.to_datetime(max(a["recorded_at"] for a in reg)).tz_convert(TZ).strftime("%d-%m-%Y %H:%M") if reg
                  else 'Se guardan automáticamente al presionar «Guardar asistencia».')
        en_sitio = sum(1 for i in insc if i["source"] == "teacher")
        cupos = f'{len(insc)}/{s["capacity"]}' + (f" ({en_sitio} agregado{'s' if en_sitio != 1 else ''} en sitio)" if en_sitio else "")
        marcados = sum(1 for i in insc if st.session_state.get(clave(i["student_id"])) in OPC)
        st.markdown(
            '<div class="ht-card"><div class="ht-card-h"><b>Respaldo del registro</b></div>'
            f'<div class="ht-kv"><div class="k">Registra</div><div class="v"><b>{_h(quien)}</b></div></div>'
            f'<div class="ht-kv"><div class="k">Fecha y hora</div><div class="v" style="color:var(--muted)">{_h(cuando)}</div></div>'
            f'<div class="ht-kv"><div class="k">Cupos</div><div class="v"><b>{_h(cupos)}</b></div></div>'
            f'<div class="ht-kv"><div class="k">Marcados</div><div class="v"><b>{marcados} de {len(insc)}</b></div></div>'
            '<div class="ht-infobox">ⓘ Los alumnos agregados en sitio quedan marcados para que el administrador los revise.'
            + ('' if admin else ' Lo ya guardado solo lo corrige el administrador.') + '</div></div>', unsafe_allow_html=True)


@st.dialog("Agregar alumno que no se anotó", width="large")
def dlg_agregar(ses_id, fecha, capacidad, n_insc):
    modo = st.session_state.get("as_modo_dlg", "buscar")
    if modo == "nuevo":
        st.caption("Crea la ficha mínima. El administrador completará contacto y plan después.")
        nom = st.text_input("Nombre completo", key="dlg_nom")
        ap = st.text_input("Apodo (opcional)", key="dlg_ap", help="Si lo dejas vacío se usa el primer nombre.")
        a, b = st.columns(2)
        if a.button("Volver a la búsqueda", width="stretch"):
            st.session_state["as_modo_dlg"] = "buscar"
            st.rerun(scope="fragment")
        if b.button("Crear y agregar", type="primary", width="stretch"):
            if not nom.strip():
                st.error("El nombre es obligatorio.")
                return
            try:
                r = sb.table("students").insert({"full_name": nom.strip(), "nickname": (ap.strip() or nom.strip().split()[0]),
                                                 "incomplete": True, "created_via": "teacher", "created_by": me}).execute().data[0]
                sb.table("enrollments").insert({"block_session_id": ses_id, "student_id": r["id"], "source": "teacher", "created_by": me}).execute()
            except Exception:
                st.error("No se pudo crear (¿el apodo ya existe? Escribe uno distinto).")
                return
            st.session_state["as_modo_dlg"] = "buscar"
            st.session_state["_flash"] = f"Alumno «{r['nickname']}» creado y agregado. Quedó con datos incompletos para el administrador."
            st.rerun()
        return
    q = st.text_input("Buscar", key="dlg_q", placeholder="Nombre o apodo", label_visibility="collapsed", icon=":material/search:")
    ya = {e["student_id"] for e in sb.table("enrollments").select("student_id").eq("block_session_id", ses_id).eq("status", "enrolled").execute().data}
    todos = sb.table("students").select("id,full_name,nickname").eq("active", True).order("full_name").execute().data
    texto = (q or "").strip().lower()
    cand = [s for s in todos if s["id"] not in ya and (not texto or texto in s["full_name"].lower() or texto in s["nickname"].lower())][:8]
    if not texto and not cand:
        st.markdown('<div class="ht-empty">No quedan alumnos por agregar.</div>', unsafe_allow_html=True)
    if not texto:
        st.caption("Escribe parte del nombre o apodo para filtrar.")
    planes = planes_vigentes([c["id"] for c in cand], fecha)
    for c in cand:
        txt, ok = plan_txt(planes.get(c["id"]))
        x1, x2 = st.columns([3.5, 1])
        x1.markdown(f'<div class="ht-alu"><div class="ht-avatar">{_h(c["nickname"][:1].upper())}</div><div class="ht-info"><div class="a">{_h(c["full_name"])}</div>'
                    f'<div class="b" style="{"" if ok else "color:var(--red)"}">{_h(txt)}</div></div></div>', unsafe_allow_html=True)
        if ok or admin:
            if x2.button("Agregar", key=f"dlg_add_{c['id']}", type="primary", width="stretch"):
                try:
                    sb.table("enrollments").insert({"block_session_id": ses_id, "student_id": c["id"], "source": "teacher", "created_by": me}).execute()
                except Exception:
                    st.error("No se pudo agregar.")
                    return
                st.session_state["_flash"] = f"«{c['nickname']}» agregado al bloque."
                st.rerun()
        else:
            x2.markdown('<span class="ht-badge bad">Sin plan vigente</span>', unsafe_allow_html=True)
    if n_insc >= capacidad:
        st.warning(f"El bloque ya tiene {n_insc} de {capacidad} cupos; al agregar se supera el cupo.")
    st.markdown('<div class="ht-infobox" style="margin-bottom:12px">ⓘ Quedará marcado como «Agregado en sitio» y se descontará una sesión de su plan.</div>', unsafe_allow_html=True)
    a, b = st.columns(2)
    if a.button("Cancelar", width="stretch"):
        st.rerun()
    if b.button("Crear alumno nuevo", icon=":material/person_add:", width="stretch"):
        st.session_state["as_modo_dlg"] = "nuevo"
        st.rerun(scope="fragment")


def detalle_personal(ps_id: str):
    p = sb.table("personal_sessions").select(
        "id,teacher_id,starts_at,duration_min,status,notes,personal_session_students(id,external_name,attended,recorded_by,recorded_at,student_id,students(nickname,full_name))") \
        .eq("id", ps_id).execute().data[0]
    prof = nombres_profes()
    ini = pd.to_datetime(p["starts_at"]).tz_convert(TZ).to_pydatetime()
    fin = ini + timedelta(minutes=p["duration_min"])
    al = p["personal_session_students"]
    planes = planes_vigentes([x["student_id"] for x in al if x["student_id"]], ini.date())

    def clave(i):
        return f"pa_{ps_id}_{i}"

    for x in al:
        if clave(x["id"]) not in st.session_state:
            st.session_state[clave(x["id"])] = None if x["attended"] is None else ("Asistió" if x["attended"] else "No asistió")
    bloqueado = lambda x: x["attended"] is not None and not admin
    nuevos = [x for x in al if st.session_state.get(clave(x["id"])) in OPC and not bloqueado(x)
              and (x["attended"] is None or x["attended"] != (st.session_state[clave(x["id"])] == "Asistió"))]
    sub = f"{DIAS[ini.weekday()]} {ini.day} {MESES[ini.month - 1][:3]} {ini.year} · {ini:%H:%M} - {fin:%H:%M} · Personalizada"
    if encabezado("Clase personalizada", sub, bool(nuevos)):
        for x in nuevos:
            sb.table("personal_session_students").update({
                "attended": st.session_state[clave(x["id"])] == "Asistió", "recorded_by": me,
                "recorded_at": datetime.now(TZ).isoformat()}).eq("id", x["id"]).execute()
        st.session_state["_flash"] = "Asistencia guardada."
        st.rerun()
    if "_flash" in st.session_state:
        st.success(st.session_state.pop("_flash"))

    izq, der = st.columns([2.3, 1])
    claves = []
    with izq:
        with st.container(key="insc_card"):
            st.markdown(f'<div class="ht-card-h"><b>Alumnos ({len(al)})</b></div>', unsafe_allow_html=True)
            for x in al:
                if x["students"]:
                    nombre, ap = x["students"]["full_name"], x["students"]["nickname"]
                    txt, ok = plan_txt(planes.get(x["student_id"]))
                    sub2 = txt.split(" · ")[0]
                else:
                    nombre, ap, sub2 = x["external_name"], x["external_name"], "Externo (sin plan)"
                with st.container(key=f"fila_{x['id']}"):
                    c1, c2 = st.columns([1.5, 1.3])
                    c1.markdown(f'<div class="ht-alu"><div class="ht-avatar">{_h(ap[:1].upper())}</div>'
                                f'<div class="ht-info"><div class="a">{_h(nombre)}</div><div class="b">{_h(sub2)}</div></div></div>', unsafe_allow_html=True)
                    with c2:
                        st.pills("Asistencia", OPC, key=clave(x["id"]), label_visibility="collapsed", disabled=bloqueado(x))
                    claves.append(clave(x["id"]))
    css_pills(claves)
    with der:
        hechos = [x for x in al if x["attended"] is not None]
        quien = prof.get(hechos[0]["recorded_by"], "—") if hechos else perfil["full_name"]
        cuando = (pd.to_datetime(max(x["recorded_at"] for x in hechos if x["recorded_at"])).tz_convert(TZ).strftime("%d-%m-%Y %H:%M")
                  if any(x["recorded_at"] for x in hechos) else 'Se guardan automáticamente al presionar «Guardar asistencia».')
        st.markdown(
            '<div class="ht-card"><div class="ht-card-h"><b>Respaldo del registro</b></div>'
            f'<div class="ht-kv"><div class="k">Profesor de la clase</div><div class="v"><b>{_h(prof.get(p["teacher_id"], "—"))}</b></div></div>'
            f'<div class="ht-kv"><div class="k">Registra</div><div class="v"><b>{_h(quien)}</b></div></div>'
            f'<div class="ht-kv"><div class="k">Fecha y hora</div><div class="v" style="color:var(--muted)">{_h(cuando)}</div></div>'
            + (f'<div class="ht-kv"><div class="k">Notas</div><div class="v">{_h(p["notes"])}</div></div>' if p["notes"] else "")
            + '<div class="ht-infobox">ⓘ Al marcar «Asistió» se descuenta una clase personalizada del plan del alumno.'
            + ('' if admin else ' Lo ya guardado solo lo corrige el administrador.') + '</div></div>', unsafe_allow_html=True)


# Agenda unificada del equipo; el administrador conserva el registro mensual.
# El enrutador debe terminar normalmente para retirar la capa de carga de app.py.
if not admin:
    from lib.staff_attendance import attendance_portal
    attendance_portal()
else:
    mode = st.segmented_control('Vista de asistencia', ['Clases del día', 'Registro mensual'],default='Clases del día',key='staff_admin_view') or 'Clases del día'
    if mode == 'Clases del día':
        from lib.staff_attendance import attendance_portal
        attendance_portal()
    else:
        section = st.segmented_control('Tipo de clase', ['OpenBox y personalizados', 'Servicios extra'],
                                       default='OpenBox y personalizados', key='attendance_section')
        if section == 'Servicios extra':
            from lib.activity_ui import activity_attendance
            page_header('Asistencia', 'Registra la asistencia de cada clase y fecha')
            activity_attendance(sb)
        else:
            det = st.session_state.get('asis_det')
            if det:
                if det['tipo'] == 'open':
                    detalle_open(det['id'])
                else:
                    detalle_personal(det['id'])
            else:
                vista_admin()
