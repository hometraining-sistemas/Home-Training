import hashlib
import time

import pandas as pd
import streamlit as st

from lib import importer
from lib.auth import current_profile, db, is_admin
from lib.excel_export import excel_book
from lib.ui import kpi_row, page_header
from lib.utils import today_cl

if not is_admin():
    st.error("Esta sección está disponible para el administrador.")
    st.stop()

page_header("Importar desde Excel", "Carga muchos datos de una vez: descarga el formato, complétalo y súbelo. "
            "El sistema revisa cada fila y no guarda nada hasta que confirmes.")
sb = db()
me = (current_profile() or {}).get("id")
FULL = "Todo (libro completo)"
STATE = st.session_state

# ---------------- Paso 1: formato ----------------
st.markdown("#### 1 · Descarga el formato")
names = [s.name for s in importer.SHEETS]
choice = st.selectbox("¿Qué quieres importar?", [FULL] + names, key="import_dataset")
if choice == FULL:
    st.caption("Un archivo con una hoja por tipo de dato. Completa solo las hojas que necesites; se importan en el orden correcto "
               "(por ejemplo, primero los alumnos y después sus planes).")
else:
    sheet = importer.BY_NAME[choice]
    st.caption(sheet.description + (" " + sheet.note if sheet.note else ""))


def _template(selection):
    # Las listas del sistema (alumnos, planes, bloques…) se refrescan cada 2 minutos como máximo.
    cache = STATE.get("_import_tpl")
    if cache and cache[0] == selection and time.time() - cache[1] < 120:
        return cache[2]
    lists = importer.reference_lists(importer.Context(sb, me))
    data = importer.template(lists, None if selection == FULL else [selection])
    STATE["_import_tpl"] = (selection, time.time(), data)
    return data


slug = "completo" if choice == FULL else importer.key(choice).replace(" ", "_")
try:
    st.download_button("Descargar formato Excel", _template(choice), file_name=f"hometraining_importar_{slug}.xlsx",
                       icon=":material/download:", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
except Exception:
    st.error("No se pudo preparar el formato. Recarga la página e inténtalo otra vez.")
st.caption("El formato trae instrucciones, columnas obligatorias marcadas con * y una hoja «Listas» con los alumnos, planes, bloques, "
           "profesores y servicios que ya existen, para escribirlos igual.")

with st.expander("¿Qué conviene saber antes de importar?"):
    st.markdown(
        "- **Nada se duplica:** lo que ya existe (mismo apodo, mismo plan, misma clase…) se omite. Puedes volver a subir el mismo archivo.\n"
        "- **Las reglas son las mismas que al cargar a mano:** cada inscripción a OpenBox descuenta una clase del plan vigente, "
        "la asistencia de personalizadas descuenta del plan y los bloques respetan sus cupos.\n"
        "- **Orden:** si en un mismo archivo agregas un alumno y su plan, el sistema crea primero el alumno.\n"
        "- **Cuentas del equipo:** por seguridad no se importan (requieren contraseña). Créalas en Más opciones → Profesores.\n"
        "- **Todo queda en el Registro de cambios**, con tu nombre.")

# Sin st.stop(): la página debe terminar normalmente para que app.py retire la capa de carga.
def _review(upload):
    data = upload.getvalue()
    digest = hashlib.sha256(data).hexdigest()
    if STATE.get("_import_digest") == digest:
        return
    with st.spinner("Revisando el archivo…"):
        try:
            book = importer.read_book(data)
            ctx = importer.Context(sb, me, today_cl())
            STATE["_import_report"] = importer.review(ctx, book)
            STATE["_import_error"] = None
        except ValueError as exc:
            STATE["_import_report"], STATE["_import_error"] = None, str(exc)
        except Exception:
            STATE["_import_report"], STATE["_import_error"] = None, "No se pudo revisar el archivo. Inténtalo de nuevo en unos minutos."
    STATE["_import_digest"] = digest
    STATE.pop("_import_done", None)


def _result(done):
    st.markdown("#### 3 · Resultado")
    saved = sum(1 for r in done if r.status == "saved")
    failed = [r for r in done if r.status == "failed"]
    (st.warning if failed else st.success)(f"Importación terminada: {saved} fila(s) guardadas"
                                           + (f", {len(failed)} no se pudieron guardar." if failed else "."))
    if failed:
        st.dataframe(pd.DataFrame([{"Hoja": r.sheet, "Fila": r.row, "Motivo": r.message} for r in failed]), hide_index=True, width="stretch")
    st.download_button("Descargar informe de la importación", excel_book({"Resultado": importer.report_rows(done)}),
                       file_name=f"hometraining_informe_importacion_{today_cl()}.xlsx", icon=":material/description:",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if st.button("Importar otro archivo", icon=":material/upload_file:"):
        for k in ("_import_digest", "_import_report", "_import_done", "_import_error"):
            STATE.pop(k, None)
        STATE["_import_round"] = STATE.get("_import_round", 0) + 1
        st.rerun()


ICON = {"ok": "✓", "skip": "↷", "error": "✕", "saved": "✓", "failed": "✕"}


def _report(report):
    rows = [r for items in report.values() for r in items]
    count = {k: sum(1 for r in rows if r.status == k) for k in ("ok", "skip", "error")}
    kpi_row([("Filas revisadas", str(len(rows)), f"{len(report)} hoja(s)", ""),
             ("Listas para importar", str(count["ok"]), "se guardarán al confirmar", "ok" if count["ok"] else ""),
             ("Ya existen", str(count["skip"]), "se omiten", ""),
             ("Con errores", str(count["error"]), "corrígelas en el Excel" if count["error"] else "ninguna", "bad" if count["error"] else "ok")])
    for name, items in report.items():
        bad = sum(1 for r in items if r.status == "error")
        label = f"{name} · {len(items)} fila(s)" + (f" · {bad} con error" if bad else "")
        with st.expander(label, expanded=bool(bad)):
            ordered = sorted(items, key=lambda r: ({"error": 0, "ok": 1, "skip": 2}[r.status], r.row))
            st.dataframe(pd.DataFrame([{"Fila": r.row, "Estado": f"{ICON[r.status]} {importer.STATUS_TXT[r.status]}", "Detalle": r.message}
                                       for r in ordered]), hide_index=True, width="stretch",
                         column_config={"Fila": st.column_config.NumberColumn(width=60), "Estado": st.column_config.TextColumn(width=190),
                                        "Detalle": st.column_config.TextColumn(width=900)})

    st.markdown("#### 3 · Confirma la importación")
    if not count["ok"]:
        st.info("No hay filas nuevas para importar." + (" Corrige las filas con error y vuelve a subir el archivo." if count["error"] else ""))
        return
    partial = True
    if count["error"]:
        st.warning(f"{count['error']} fila(s) tienen errores. Lo ideal es corregirlas en el Excel y volver a subirlo.")
        partial = st.checkbox(f"Importar igual las {count['ok']} fila(s) correctas (las filas con error no se guardan)", key="import_partial")
    if st.button(f"Importar {count['ok']} fila(s)", type="primary", icon=":material/check:", disabled=not partial):
        bar = st.progress(0.0, text="Guardando…")
        ctx = importer.Context(sb, me, today_cl())
        STATE["_import_done"] = importer.run(ctx, report, lambda n, total: bar.progress(n / total, text=f"Guardando {n} de {total}…"))
        st.rerun()


# ---------------- Paso 2: subir y revisar ----------------
st.markdown("#### 2 · Sube el archivo completado")
upload = st.file_uploader("Archivo Excel (.xlsx)", type=["xlsx"], key=f"import_file_{STATE.get('_import_round', 0)}")
if upload:
    _review(upload)
    if STATE.get("_import_error"):
        st.error(STATE["_import_error"])
    elif STATE.get("_import_done"):
        _result(STATE["_import_done"])
    elif STATE.get("_import_report"):
        _report(STATE["_import_report"])
