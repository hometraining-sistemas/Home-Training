from datetime import date, timedelta
from html import escape

import pandas as pd
import streamlit as st
from lib.auth import db, is_admin, current_profile
from lib.planes import METODOS, METODO_TXT, planes_activos, asignar_plan
from lib.payments import settle, all_rows
from lib.student_usage import relevant_plan, load_usage_review, review_text
from lib.ui import page_header
from lib.utils import clp, today_cl, MESES
from lib.edad import a_fecha, aviso_plan, campo_nacimiento, edad_en, guardar_nacimiento, mostrar_control, selector_fecha

sb = db()
admin = is_admin()
me = current_profile()["id"]
hoy = today_cl()


def _h(s) -> str:
    return escape(str(s if s is not None else ""))


def fdate(d) -> str:
    d = date.fromisoformat(str(d)[:10])
    return f"{d.day:02d} {MESES[d.month - 1][:3]} {d.year}"


CSS = """
<style>
.st-key-tabla_alumnos { background: var(--card); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; gap: 0 !important; }
.st-key-tabla_alumnos [data-testid="stVerticalBlock"] { gap: 0 !important; }
.st-key-tabla_alumnos [data-testid="stHorizontalBlock"] { padding: 12px 20px; border-top: 1px solid var(--line); align-items: center; gap: 8px; }
.st-key-th_alumnos [data-testid="stHorizontalBlock"] { background: var(--track) !important; border-top: 0 !important; padding: 10px 20px !important; }
.st-key-tabla_alumnos button p { font-size: 13px !important; }
/* Streamlit agrega un margen negativo bajo cada texto: sin espacio entre filas, los textos se montan. */
.st-key-tabla_alumnos [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
.st-key-filtro_alumnos [role="radiogroup"] { flex-wrap: wrap !important; overflow: visible !important; mask-image: none !important; -webkit-mask-image: none !important; }
.ht-sub3 { font-size: 12px; line-height: 1.4; color: var(--muted); margin-top: 4px; }
.st-key-tabla_alumnos [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] { padding: 0; border: 0; background: transparent; }
.ht-th { font-size: 11px; font-weight: 600; letter-spacing: 0.04em; color: var(--muted); text-transform: uppercase; }
.ht-td { font-size: 14px; color: var(--text); }
.ht-cellal { display: flex; align-items: center; gap: 12px; }
.ht-ses { display: flex; align-items: center; gap: 10px; font-size: 14px; font-weight: 600; color: var(--text); }
.ht-ses .ht-bar { width: 90px; }
.ht-badge.mute { background: var(--track); color: var(--muted); }
.ht-sub2 { font-size: 11px; font-weight: 500; color: var(--amber); margin-top: 4px; }
[class*="st-key-ver_"] button, [class*="st-key-ver_"] button p { color: var(--lime-text) !important; }
.ht-mini-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-top: 12px; }
.ht-mini { background: var(--bg); border: 1px solid var(--line); border-radius: 12px; padding: 14px; display: flex; flex-direction: column; gap: 6px; }
.ht-mini .l { font-size: 10px; font-weight: 600; letter-spacing: 0.04em; color: var(--muted); text-transform: uppercase; }
.ht-mini .v { font-size: 24px; font-weight: 700; color: var(--text); line-height: 1.1; }
.ht-mini .v.ok { color: var(--green); } .ht-mini .v.warn { color: var(--amber); } .ht-mini .v.bad { color: var(--red); }
.ht-mini .n { font-size: 12px; color: var(--muted); }
.ht-mini .ht-bar { width: 100%; }
.ht-planhead { display: flex; align-items: center; gap: 10px; }
.ht-planhead b { font-size: 16px; color: var(--text); } .ht-planhead span { font-size: 14px; color: var(--muted); }
.ht-planhead .ht-badge { margin-left: auto; }
.ht-h2 { font-size: 16px; font-weight: 700; color: var(--text); margin: 22px 0 10px; }
.ht-tbl { background: var(--card); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }
.ht-tbl .r { display: grid; grid-template-columns: 0.8fr 1.8fr 1.4fr 1fr; gap: 8px; padding: 14px 20px; border-top: 1px solid var(--line); align-items: center; font-size: 14px; color: var(--text); }
.ht-tbl .r.h { background: var(--track); border-top: 0; padding: 10px 20px; font-size: 11px; font-weight: 600; color: var(--muted); letter-spacing: 0.04em; text-transform: uppercase; }
.ht-kv { padding: 6px 0; } .ht-kv .k { font-size: 10px; font-weight: 600; letter-spacing: 0.04em; color: var(--muted); text-transform: uppercase; } .ht-kv .v { font-size: 14px; color: var(--text); margin-top: 2px; }
.ht-pay { display: flex; justify-content: space-between; align-items: flex-start; padding: 12px 0; border-top: 1px solid var(--line); }
.ht-pay:first-of-type { border-top: 0; }
.ht-pay .a { font-size: 14px; font-weight: 600; color: var(--text); } .ht-pay .b { font-size: 12px; color: var(--muted); margin-top: 2px; }
.ht-pay .m { text-align: right; font-size: 14px; font-weight: 700; color: var(--text); display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
@media (max-width: 900px) { .ht-mini-row { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

if "_flash" in st.session_state:
    st.success(st.session_state.pop("_flash"))


# ---------------------------------------------------------------- datos
def cargar_planes():
    """Plan más relevante de cada alumno: el vigente que vence más tarde o, si no hay, el más reciente."""
    rows = all_rows(lambda a,b:sb.table('student_plans').select('*').order('id').range(a,b))
    return {sid:relevant_plan([p for p in rows if p['student_id']==sid],hoy) for sid in {p['student_id'] for p in rows}},rows


def estado_de(al, plan):
    if not al["active"]:
        return "Inactivo", "mute"
    if not plan:
        return "Sin plan", "mute"
    if str(plan['starts_on'])>str(hoy):
        return 'Por iniciar','warn'
    if plan["status"] == "exhausted":
        return "Agotado", "bad"
    if str(plan["expires_on"]) < str(hoy):
        return "Vencido", "bad"
    if str(plan["expires_on"]) <= str(hoy + timedelta(days=7)):
        return "Por vencer", "warn"
    return "Activo", "ok"


def restantes(plan):
    """(texto, porcentaje, tono) de clases Open Box restantes."""
    if not plan:
        return "—", 0, ""
    total, usado = plan["open_box_total"], plan["open_box_used"]
    if total is None:
        return "∞", 100, ""
    quedan = max(0, total - usado)
    pct = round(100 * quedan / total) if total else 0
    tono = "bad" if pct <= 15 else ("warn" if pct <= 40 else "")
    return f"{quedan}/{total}", pct, tono


def barra(pct, tono):
    return f'<div class="ht-bar {tono}"><i style="width:{max(pct, 3) if pct else 0}%"></i></div>'


# ---------------------------------------------------------------- diálogos
def campo_plan(prefijo, plan_defecto_nombre=None, alumno_id=None):
    """Campos de «Plan contratado». Devuelve un diccionario con los valores elegidos."""
    planes = planes_activos(sb)
    idx = next((i for i, p in enumerate(planes) if p["name"] == plan_defecto_nombre), 0)
    plan = st.selectbox("Tipo de plan", planes, index=idx, format_func=lambda p: f"{p['name']} · {clp(p['price'])}", key=f"{prefijo}_plan")
    if plan.get("notes"):
        st.caption(plan["notes"])
    c1, c2 = st.columns(2)
    inicio = c1.date_input("Fecha de inicio", value=hoy, key=f"{prefijo}_ini", format="DD/MM/YYYY")
    dias = c2.number_input("Días de vigencia (editable)", min_value=1, value=int(plan["validity_days"]), key=f"{prefijo}_dias_{plan['id']}")
    ob = "ilimitadas" if plan["open_box_classes"] is None else plan["open_box_classes"]
    st.caption(f"Vence el {fdate(inicio + timedelta(days=int(dias)))} · Open Box: {ob} · Personalizadas: {plan['personal_classes']}")
    nacimiento = campo_nacimiento(sb, plan, alumno_id, inicio, prefijo)
    c3, c4 = st.columns(2)
    estado = c3.selectbox("Estado de pago (registro manual)", ["Pagado", "Pendiente"], key=f"{prefijo}_est")
    metodo = c4.selectbox("Medio de pago", METODOS, format_func=METODO_TXT.get, key=f"{prefijo}_met")
    monto = st.number_input("Monto (CLP)", min_value=0, step=1000, value=int(plan["price"]), key=f"{prefijo}_monto_{plan['id']}",
                            help="Puedes ajustarlo si hay descuento.")
    return {"plan": plan, "inicio": inicio, "dias": dias, "estado": "paid" if estado == "Pagado" else "pending", "metodo": metodo, "monto": monto, "nacimiento": nacimiento}


@st.dialog("Nuevo alumno", width="large")
def dlg_nuevo():
    st.caption("Registra al alumno y, si corresponde, asígnale un plan.")
    c1, c2 = st.columns(2)
    nombre = c1.text_input("Nombre completo", key="n_nombre")
    apodo = c2.text_input("Apodo único (opcional)", key="n_apodo", help="Como escribe en WhatsApp. Si lo dejas vacío se usa el primer nombre.")
    c3, c4 = st.columns(2)
    mail = c3.text_input("Correo electrónico", key="n_mail")
    tel = c4.text_input("Teléfono", key="n_tel")
    con_plan = st.toggle("Asignar un plan ahora", value=True, key="n_conplan")
    datos = campo_plan("n") if con_plan else None
    a, b = st.columns(2)
    if a.button("Cancelar", width="stretch", key="n_cancel"):
        st.rerun()
    if b.button("Guardar alumno", type="primary", icon=":material/check:", width="stretch", key="n_ok"):
        if not nombre.strip():
            st.error("El nombre completo es obligatorio.")
            return
        ap = apodo.strip() or nombre.strip().split()[0]
        try:
            r = sb.table("students").insert({"full_name": nombre.strip(), "nickname": ap}).execute()
        except Exception:
            st.error(f"No se pudo guardar: el apodo «{ap}» ya existe. Escribe otro apodo.")
            return
        sid = r.data[0]["id"]
        try:
            sb.table("student_contacts").insert({"student_id": sid, "phone": tel.strip() or None, "email": mail.strip() or None}).execute()
            if datos:
                asignar_plan(sb, me, sid, datos["plan"], datos["inicio"], datos["dias"], datos["monto"], datos["estado"], datos["metodo"])
                datos["aviso"] = guardar_nacimiento(sb, sid, datos["nacimiento"]) if datos["nacimiento"] else ""
        except Exception:
            st.session_state["_flash"] = "El alumno se creó, pero faltó guardar su contacto o su plan. Revísalo en su ficha."
            st.session_state["alumno_ficha"] = sid
            st.rerun()
        st.session_state["_flash"] = f"Alumno «{ap}» creado" + (f" con el plan «{datos['plan']['name']}».{datos['aviso']}" if datos else ".")
        st.rerun()


@st.dialog("Editar datos", width="medium")
def dlg_editar(al, cont, plan=None):
    c1, c2 = st.columns(2)
    nom = c1.text_input("Nombre completo", value=al["full_name"], key="e_nom")
    ap = c2.text_input("Apodo único", value=al["nickname"], key="e_ap")
    c3, c4 = st.columns(2)
    mail = c3.text_input("Correo electrónico", value=cont.get("email") or "", key="e_mail")
    tel = c4.text_input("Teléfono", value=cont.get("phone") or "", key="e_tel")
    guardada = a_fecha(cont.get("birth_date"))
    nac, error_fecha = selector_fecha(guardada, f"e_nac_{al['id']}")
    mostrar_control(sb, plan, nac, error_fecha)
    act = st.toggle("Alumno activo", value=al["active"], key="e_act", help="Desactiva a quien ya no entrena. No se borra su historial.")
    if st.button("Guardar cambios", type="primary", width="stretch", key="e_ok"):
        if not nom.strip() or not ap.strip():
            st.error("Nombre y apodo son obligatorios.")
            return
        if error_fecha:
            st.error(error_fecha)
            return
        try:
            sb.table("students").update({"full_name": nom.strip(), "nickname": ap.strip(), "active": act, "incomplete": False}).eq("id", al["id"]).execute()
            sb.table("student_contacts").upsert({"student_id": al["id"], "phone": tel.strip() or None, "email": mail.strip() or None}, on_conflict="student_id").execute()
        except Exception:
            st.error("No se pudo guardar (¿el apodo ya existe?).")
            return
        aviso = guardar_nacimiento(sb, al["id"], nac) if nac != guardada else ""
        st.session_state["_flash"] = "Datos guardados." + aviso
        st.rerun()


@st.dialog("Renovar plan", width="large")
def dlg_renovar(al, plan_actual):
    st.caption(f"Alumno: {al['full_name']}" + (f" · plan actual: {plan_actual['plan_name']} (vence {fdate(plan_actual['expires_on'])})" if plan_actual else ""))
    datos = campo_plan("r", plan_actual["plan_name"] if plan_actual else None, al["id"])
    if st.button("Renovar plan", type="primary", width="stretch", key="r_ok"):
        try:
            asignar_plan(sb, me, al["id"], datos["plan"], datos["inicio"], datos["dias"], datos["monto"], datos["estado"], datos["metodo"])
        except Exception:
            st.error("No se pudo renovar el plan.")
            return
        aviso = guardar_nacimiento(sb, al["id"], datos["nacimiento"]) if datos["nacimiento"] else ""
        st.session_state["_flash"] = f"Plan «{datos['plan']['name']}» asignado a {al['nickname']}.{aviso}"
        st.rerun()


@st.dialog("Registrar pago", width="medium")
def dlg_pago(al):
    pend = sb.table("payments").select("id,amount,method,created_at,student_plans(plan_name)").eq("student_id", al["id"]).eq("status", "pending") \
        .order("created_at").execute().data
    sel = st.radio("¿Qué pago registras?", pend + [None], key="p_sel",
                   format_func=lambda p: "Un pago nuevo" if p is None else f"Pendiente: {(p['student_plans'] or {}).get('plan_name', 'pago')} · {clp(p['amount'])} · {p['created_at'][:10]}")
    met = st.selectbox("Medio de pago", METODOS, format_func=METODO_TXT.get, key="p_met")
    sp, monto = None, 0
    if sel is None:
        planes = sb.table("student_plans").select("id,plan_name,starts_on").eq("student_id", al["id"]).in_("status", ["active", "exhausted"]).order("starts_on", desc=True).execute().data
        sp = st.selectbox("Plan al que corresponde", planes + [None], format_func=lambda p: "Sin plan asociado" if p is None else f"{p['plan_name']} (desde {fdate(p['starts_on'])})", key="p_plan")
        monto = st.number_input("Monto (CLP)", min_value=0, step=1000, key="p_monto")
    if st.button("Guardar pago", type="primary", width="stretch", key="p_ok"):
        ahora = pd.Timestamp.now(tz="America/Santiago").isoformat()
        try:
            if sel is None:
                if not monto:
                    st.error("Indica el monto del pago.")
                    return
                sb.table("payments").insert({"student_id": al["id"], "student_plan_id": sp["id"] if sp else None, "amount": int(monto),
                                             "method": met, "status": "paid", "paid_at": ahora, "created_by": me}).execute()
            else:
                settle(sb, sel, met, hoy)
        except Exception:
            st.error("No se pudo registrar el pago.")
            return
        st.session_state["_flash"] = "Pago registrado."
        st.rerun()


# ---------------------------------------------------------------- ficha
def ficha(sid):
    res = sb.table("students").select("id,full_name,nickname,active,incomplete,created_at").eq("id", sid).execute().data
    if not res:
        st.session_state["alumno_ficha"] = None
        st.rerun()
    al = res[0]
    cont = {}
    if admin:
        c = sb.table("student_contacts").select("*").eq("student_id", sid).execute().data
        cont = c[0] if c else {}
    planes = sb.table("student_plans").select("*").eq("student_id", sid).order("starts_on", desc=True).execute().data
    plan = relevant_plan(planes,hoy)
    est, tono = estado_de(al, plan)

    if st.button("Volver al listado", icon=":material/arrow_back:", type="tertiary", key="volver_lista"):
        st.session_state["alumno_ficha"] = None
        st.rerun()

    c1, c2 = st.columns([2, 3], vertical_alignment="center")
    with c1:
        page_header(al["full_name"], f"Ficha del alumno · Apodo: {al['nickname']} · Alumno desde {fdate(al['created_at'])}")
    with c2:
        if admin:
            b1, b2, b3 = st.columns([1, 1.15, 1])
            if b1.button("Editar datos", width="stretch", key="f_edit"):
                dlg_editar(al, cont, plan)
            if b2.button("Registrar pago", width="stretch", key="f_pago"):
                dlg_pago(al)
            if b3.button("Renovar plan", type="primary", width="stretch", key="f_renov"):
                dlg_renovar(al, plan)

    izq, der = st.columns([2.1, 1], gap="medium")
    with izq:
        st.caption('OpenBox se descuenta al inscribirse, una sola vez. Marcar asistencia no vuelve a descontar. Una cancelación dentro del plazo devuelve la sesión. Las personalizadas se descuentan al marcar presente.')
        if plan:
            _, ob_pct, ob_t = restantes(plan)
            if plan["open_box_total"] is None:
                ob_val = "∞"
            else:
                ob_val = f"{max(0, plan['open_box_total'] - plan['open_box_used'])} / {plan['open_box_total']}"
            if plan["personal_total"]:
                pq = max(0, plan["personal_total"] - plan["personal_used"])
                pe_val, pe_pct = f"{pq} / {plan['personal_total']}", round(100 * pq / plan["personal_total"])
            else:
                pe_val, pe_pct = "—", 0
            dias_q = (date.fromisoformat(str(plan["expires_on"])) - hoy).days
            vig_n = f"Quedan {dias_q} días" if dias_q >= 0 else f"Venció hace {-dias_q} días"
            vig_t = "bad" if dias_q < 0 else ("warn" if dias_q <= 7 else "")
            pago_txt, pago_t, pago_n = "—", "", "Sin pago registrado"
            if admin:
                pg = sb.table("payments").select("amount,method,status").eq("student_plan_id", plan["id"]).neq("status", "void").order("created_at", desc=True).limit(1).execute().data
                if pg:
                    pago_txt, pago_t = ("Pagado", "ok") if pg[0]["status"] == "paid" else ("Pendiente", "warn")
                    pago_n = f"{clp(pg[0]['amount'])} · {METODO_TXT.get(pg[0]['method'], '—')}"
            else:
                pago_n = "Solo el administrador"
            html = (
                f'<div class="ht-card"><div class="ht-planhead"><b>Plan actual</b><span>{_h(plan["plan_name"])}</span><div class="ht-badge {tono}">{_h(est)}</div></div>'
                '<div class="ht-mini-row">'
                f'<div class="ht-mini"><div class="l">Clases Open Box</div><div class="v">{_h(ob_val)}</div><div class="n">restantes</div>{barra(ob_pct, ob_t)}</div>'
                f'<div class="ht-mini"><div class="l">Personalizadas</div><div class="v">{_h(pe_val)}</div><div class="n">restantes</div>{barra(pe_pct, "")}</div>'
                f'<div class="ht-mini"><div class="l">Vigencia hasta</div><div class="v {vig_t}" style="font-size:20px">{_h(fdate(plan["expires_on"]))}</div><div class="n">{_h(vig_n)}</div></div>'
                f'<div class="ht-mini"><div class="l">Pago</div><div class="v {pago_t}">{_h(pago_txt)}</div><div class="n">{_h(pago_n)}</div></div>'
                '</div></div>')
        else:
            html = ('<div class="ht-card"><div class="ht-planhead"><b>Plan actual</b></div><div class="ht-empty">Este alumno aún no tiene planes.'
                    + (' Usa «Renovar plan» para asignarle uno.' if admin else '') + '</div></div>')
        st.markdown(html, unsafe_allow_html=True)
        aviso_edad = aviso_plan(sb, plan, cont.get("birth_date")) if admin else ""
        if aviso_edad:
            st.caption(f":orange[{aviso_edad}]")

        try:
            review=load_usage_review(sb,planes,hoy,sid).get(sid,{})
        except Exception:
            review=None
            st.warning('No pudimos revisar la cobertura de las clases de este alumno.')
        if review is not None:
            with st.expander('Revisión de clases y planes',expanded=bool(review_text(review))):
                messages=review_text(review)
                if messages:
                    for message in messages:st.warning(message)
                else:st.success('No hay alertas de cobertura de OpenBox ni exceso en los contadores de planes.')
                st.caption('Los casos por regularizar no crean cobros ni descuentan el plan siguiente automáticamente. El total de reservas puede incluir las asistencias por regularizar; no se suman como deudas distintas.')
                details=review.get('details',[])
                if details:st.dataframe(sorted(details,key=lambda r:r['Fecha'],reverse=True),hide_index=True,width='stretch')

        st.markdown('<div class="ht-h2">Asistencia reciente</div>', unsafe_allow_html=True)
        asis = sb.table("attendance").select("status,recorded_at,block_sessions(session_date,blocks(name)),profiles(full_name)") \
            .eq("student_id", sid).order("recorded_at", desc=True).limit(8).execute().data
        filas = '<div class="r h"><div>Fecha</div><div>Clase</div><div>Registró</div><div>Estado</div></div>'
        for a in asis:
            bs = a.get("block_sessions") or {}
            fecha = date.fromisoformat(str(bs.get("session_date") or a["recorded_at"])[:10])
            etiq, t = ("Asistió", "ok") if a["status"] == "present" else ("No asistió", "bad")
            bloque = ((bs.get("blocks") or {}).get("name")) or ""
            filas += (f'<div class="r"><div>{fecha.day:02d} {MESES[fecha.month - 1][:3]}</div><div>Bloque {_h(bloque)}</div>'
                      f'<div>{_h((a.get("profiles") or {}).get("full_name") or "—")}</div><div><span class="ht-badge {t}">{etiq}</span></div></div>')
        if not asis:
            filas += '<div class="r"><div class="ht-empty" style="grid-column:1/-1">Aún no hay asistencias registradas.</div></div>'
        st.markdown(f'<div class="ht-tbl">{filas}</div>', unsafe_allow_html=True)

    with der:
        def kv(k, v):
            return f'<div class="ht-kv"><div class="k">{k}</div><div class="v">{_h(v) or "—"}</div></div>'
        datos = kv("Nombre completo", al["full_name"]) + kv("Apodo único", al["nickname"])
        if admin:
            datos += kv("Correo electrónico", cont.get("email")) + kv("Teléfono", cont.get("phone"))
            if cont.get("birth_date"):
                datos += kv("Fecha de nacimiento", f"{fdate(cont['birth_date'])} · {edad_en(cont['birth_date'], hoy)} años")
        else:
            datos += '<div class="ht-empty">El contacto y los pagos son visibles solo para el administrador.</div>'
        inc = '<span class="ht-badge warn">Datos incompletos</span>' if al["incomplete"] else ""
        st.markdown(f'<div class="ht-card"><div class="ht-card-h"><b>Datos personales</b>{inc}</div>{datos}</div>', unsafe_allow_html=True)

        if admin:
            pgs = sb.table("payments").select("amount,method,status,paid_at,created_at,student_plans(plan_name)").eq("student_id", sid) \
                .order("created_at", desc=True).limit(4).execute().data
            cuerpo = ""
            for p in pgs:
                et, t = {"paid": ("Pagado", "ok"), "pending": ("Pendiente", "warn"), "void": ("Anulado", "bad")}[p["status"]]
                cuerpo += (f'<div class="ht-pay"><div><div class="a">{_h(fdate(p["paid_at"] or p["created_at"]))}</div>'
                           f'<div class="b">{_h((p["student_plans"] or {}).get("plan_name") or "Pago")} · {_h(METODO_TXT.get(p["method"], "—"))}</div></div>'
                           f'<div class="m">{clp(p["amount"])}<span class="ht-badge {t}">{et}</span></div></div>')
            vacio = '<div class="ht-empty">Sin pagos registrados.</div>'
            st.markdown(f'<div style="height:16px"></div><div class="ht-card"><div class="ht-card-h"><b>Pagos</b></div>{cuerpo or vacio}</div>', unsafe_allow_html=True)

        sv = sb.table("service_participants").select("extra_services(name)").eq("student_id", sid).eq("active", True).execute().data
        cuerpo = "".join(f'<div class="ht-pay"><div class="a">{_h((s.get("extra_services") or {}).get("name"))}</div><span class="ht-badge ok">Inscrito</span></div>' for s in sv)
        vacio = '<div class="ht-empty">Sin servicios extra.</div>'
        st.markdown(f'<div style="height:16px"></div><div class="ht-card"><div class="ht-card-h"><b>Servicios extra</b></div>{cuerpo or vacio}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------- listado
def listado():
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    with c1:
        page_header("Alumnos", "Planes, sesiones restantes y vigencia de cada alumno")
    with c2:
        if admin and st.button("Nuevo alumno", icon=":material/add:", type="primary", width="stretch", key="btn_nuevo"):
            dlg_nuevo()

    sel = "id,full_name,nickname,active,incomplete,created_at" + (",student_contacts(email)" if admin else "")
    alumnos = sb.table("students").select(sel).order("full_name").execute().data
    planes,all_plans = cargar_planes()
    try:
        reviews=load_usage_review(sb,all_plans,hoy)
    except Exception:
        reviews=None
        st.warning('No pudimos cargar las alertas de clases. Los saldos de los planes siguen visibles.')
    st.caption('OpenBox: el saldo ya considera las inscripciones; pasar la lista no descuenta de nuevo. Las alertas de cobertura son casos para revisar, no cobros automáticos.')
    pendientes = set()
    if admin:
        pendientes = {p["student_id"] for p in sb.table("payments").select("student_id").eq("status", "pending").limit(3000).execute().data if p["student_id"]}

    filtros = ["Todos", "Activos", "Por vencer", "Vencidos", "Clases por regularizar", "Plan excedido", "Sin plan"] + (["Pago pendiente"] if admin else [])
    f1, f2, f3 = st.columns([2.2, 4.5, 1.2], vertical_alignment="center")
    q = f1.text_input("Buscar", placeholder="Buscar alumno por nombre o apodo...", label_visibility="collapsed", icon=":material/search:", key="q_alumnos")
    filtro = f2.pills("Filtro", filtros, default="Todos", label_visibility="collapsed", key="filtro_alumnos") or "Todos"

    filas = []
    for a in alumnos:
        plan = planes.get(a["id"])
        est, t = estado_de(a, plan)
        email = ((a.get("student_contacts") or {}).get("email") or "") if admin else ""
        if q and q.strip().lower() not in f"{a['full_name']} {a['nickname']} {email}".lower():
            continue
        if filtro == "Activos" and est != "Activo":
            continue
        if filtro == "Por vencer" and est != "Por vencer":
            continue
        if filtro == "Vencidos" and est not in ("Vencido", "Agotado"):
            continue
        if filtro == "Pago pendiente" and a["id"] not in pendientes:
            continue
        review=(reviews or {}).get(a['id'],{})
        if filtro=='Clases por regularizar' and not (review.get('present_uncovered') or review.get('reservations_uncovered')):continue
        if filtro=='Plan excedido' and not review.get('excess'):continue
        if filtro=='Sin plan' and plan:continue
        filas.append((a, plan, est, t, email))
    f3.markdown(f'<div style="text-align:right;color:var(--muted);font-size:13px">{len(filas)} alumno{"s" if len(filas) != 1 else ""}</div>', unsafe_allow_html=True)

    if not filas:
        st.markdown('<div class="ht-card"><div class="ht-empty">No hay alumnos con esos filtros.</div></div>', unsafe_allow_html=True)
        return

    limite = st.session_state.get("alumnos_limite", 25)
    W = [2.7, 1.5, 1.9, 1.4, 1.3, 1.9]
    with st.container(key="tabla_alumnos"):
        with st.container(key="th_alumnos"):
            cols = st.columns(W)
            for c, t in zip(cols, ["Alumno", "Plan", "Sesiones restantes", "Vigencia hasta", "Estado", "Acciones"]):
                c.markdown(f'<div class="ht-th">{t}</div>', unsafe_allow_html=True)
        for a, plan, est, t, email in filas[:limite]:
            txt, pct, tono = restantes(plan)
            c = st.columns(W)
            c[0].markdown(f'<div class="ht-cellal"><div class="ht-avatar">{_h(a["full_name"][:1].upper())}</div><div class="ht-info">'
                          f'<div class="a">{_h(a["full_name"])}</div><div class="b">{_h(email or a["nickname"])}</div></div></div>', unsafe_allow_html=True)
            c[1].markdown(f'<div class="ht-td">{_h(plan["plan_name"]) if plan else "—"}</div>', unsafe_allow_html=True)
            uso = ""
            if plan:
                uso = f'<div class="ht-sub3">OpenBox usadas: {plan["open_box_used"]}'
                if plan["personal_total"]:
                    uso += f'<br>Personalizadas usadas: {plan["personal_used"]}/{plan["personal_total"]}'
                uso += '</div>'
            c[2].markdown(f'<div class="ht-ses">{_h(txt)}{barra(pct, tono) if plan else ""}</div>{uso}', unsafe_allow_html=True)
            c[3].markdown(f'<div class="ht-td">{_h(fdate(plan["expires_on"])) if plan else "—"}</div>', unsafe_allow_html=True)
            pend = '<div class="ht-sub2">Pago pendiente</div>' if a["id"] in pendientes else ""
            avisos = "".join(f'<div class="ht-sub2">⚠ {_h(m)}</div>' for m in review_text((reviews or {}).get(a['id'], {})))
            c[4].markdown(f'<div><span class="ht-badge {t}">{_h(est)}</span>{pend}{avisos}</div>', unsafe_allow_html=True)
            with c[5]:
                b1, b2 = st.columns(2)
                if b1.button("Ver ficha", type="tertiary", key=f"ver_{a['id']}"):
                    st.session_state["alumno_ficha"] = a["id"]
                    st.rerun()
                if admin and b2.button("Renovar", type="tertiary", key=f"ren_{a['id']}"):
                    dlg_renovar(a, plan)
    if len(filas) > limite:
        if st.button(f"Mostrar más ({len(filas) - limite} restantes)", key="mas_alumnos"):
            st.session_state["alumnos_limite"] = limite + 25
            st.rerun()
    if not admin:
        st.caption("Los profesores ven solo nombre, apodo y plan; los datos de contacto y los pagos son del administrador.")


if st.session_state.get("alumno_ficha"):
    ficha(st.session_state["alumno_ficha"])
else:
    listado()
