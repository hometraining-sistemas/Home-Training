import logging
from datetime import timedelta

import streamlit as st

from lib.auth import db, is_admin
from lib.excel_export import excel_book
from lib.export_data import DATASETS
from lib.ui import page_header
from lib.utils import today_cl

if not is_admin():
    st.error("Esta sección está disponible para el administrador.")
    st.stop()

page_header("Exportar a Excel", "Cada exportación queda anotada en el registro de cambios. El archivo descargado no está cifrado: guárdalo en un lugar seguro.")
sb = db()
FULL = "Todo (libro completo)"
hoy = today_cl()

ds = st.selectbox("¿Qué quieres exportar?", [FULL] + list(DATASETS), key="export_dataset")
uses_dates = ds == FULL or DATASETS[ds][1]
if uses_dates:
    c1, c2 = st.columns(2)
    desde = c1.date_input("Desde", value=hoy.replace(day=1) - timedelta(days=30), key="export_from")
    hasta = c2.date_input("Hasta", value=hoy, key="export_to")
    st.caption("Las fechas se aplican a pagos, asistencia, inscripciones y clases. Alumnos, horarios, planes, servicios y equipo se exportan completos.")
else:
    desde = hasta = hoy
    st.caption("Esta lista se exporta completa; no depende de fechas.")
with_contact = ds in ("Alumnos", FULL) and st.checkbox("Incluir teléfono y correo de los alumnos (datos sensibles)", value=False, key="export_contact")
st.caption("En Excel: fechas en día-mes-año y horas de Chile, montos en pesos, encabezados con filtro y la primera fila fija. "
           "Puedes ordenar, filtrar u ocultar columnas sin perder información.")

if uses_dates and desde > hasta:
    st.error("La fecha «Desde» debe ser anterior a «Hasta».")
elif st.button("Preparar archivo", type="primary", icon=":material/table_view:"):
    chosen = list(DATASETS) if ds == FULL else [ds]
    sheets, counts, failed = {}, {}, []
    with st.spinner("Preparando el archivo…"):
        for name in chosen:
            builder, _ = DATASETS[name]
            try:
                rows = builder(sb, desde, hasta, contacts=with_contact) if name == "Alumnos" else builder(sb, desde, hasta)
            except Exception as exc:
                # Una hoja con problemas no impide descargar las demás.
                logging.getLogger(__name__).warning("No se pudo preparar la hoja %s: %s", name, type(exc).__name__)
                failed.append(name)
                continue
            sheets[name], counts[name] = rows, len(rows)
    if failed:
        st.warning("No se pudo preparar: " + ", ".join(failed) + ". " +
                   ("El resto del archivo está listo para descargar." if sheets else "Vuelve a intentarlo en unos minutos."))
    if sheets and not any(counts.values()):
        st.info("No hay datos para exportar con esos filtros.")
    elif sheets:
        data = excel_book(sheets)
        sb.rpc("log_export", {"p_dataset": ds + (" (con contacto)" if with_contact else "")}).execute()
        slug = "completo" if ds == FULL else ds.lower().replace(" · ", "_").replace(" ", "_")
        st.download_button("Descargar Excel", data, file_name=f"hometraining_{slug}_{hoy}.xlsx", type="primary", icon=":material/download:",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        st.caption(" · ".join(f"{name}: {n} fila(s)" for name, n in counts.items()))
