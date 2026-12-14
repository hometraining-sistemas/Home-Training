"""Reglas compartidas para escritorio, tablet y teléfono."""

CSS = """
/* Distribuir las tarjetas según el espacio que realmente queda junto al menú. */
.ht-kpis { grid-template-columns: repeat(auto-fit, minmax(min(100%, 160px), 1fr)); }
.ht-two { grid-template-columns: repeat(auto-fit, minmax(min(100%, 330px), 1fr)); }
.ht-head, .ht-card-h, .ht-planhead { min-width: 0; flex-wrap: wrap; }
.ht-title, .ht-sub, .ht-kpi .v, .ht-kpi .n { overflow-wrap: anywhere; }
[data-testid="stMainBlockContainer"], [data-testid="stVerticalBlock"],
[data-testid="stHorizontalBlock"], [data-testid="stColumn"] { min-width: 0; }
[data-testid="stMain"] [data-testid="stSegmentedControl"] { max-width: 100%; overflow-x: auto; overscroll-behavior-x: contain; }
[data-testid="stMain"] [data-testid="stSegmentedControl"] button { flex-shrink: 0; }
[data-testid="stMain"] [data-testid="stButtonGroup"] [role="group"]:has([data-variant="pills"]) { flex-wrap: wrap; overflow-x: visible; mask-image: none; }
[data-testid="stMain"] [data-testid="stButtonGroup"] [role="group"]:has([data-variant="segmented_control"]) { max-width: 100%; overflow-x: auto; overscroll-behavior-x: contain; }
[data-testid="stDialog"] [role="dialog"] { max-width: calc(100vw - 24px); max-height: calc(100dvh - 24px); overflow-y: auto; }

/* Las tablas con acciones conservan encabezados y columnas alineados. */
[data-testid="stMain"] :is(.st-key-tabla_alumnos, .st-key-tabla_asis) {
  max-width: 100%; min-width: 0; overflow-x: auto !important; overscroll-behavior-x: contain;
}
[data-testid="stMain"] :is(.st-key-tabla_alumnos, .st-key-tabla_asis) [data-testid="stHorizontalBlock"] {
  min-width: 880px; flex-wrap: nowrap !important;
}
[data-testid="stMain"] :is(.st-key-tabla_alumnos, .st-key-tabla_asis) [data-testid="stColumn"] {
  min-width: 0 !important; flex-basis: 0 !important;
}
[data-testid="stMain"] :is(.st-key-tabla_alumnos, .st-key-tabla_asis) [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] {
  min-width: 0; flex-wrap: wrap !important;
}
[data-testid="stMain"] .ht-grid-wrap, [data-testid="stMain"] .ht-tbl { max-width: 100%; overflow-x: auto; overscroll-behavior-x: contain; }
.ht-tbl .r { min-width: 580px; }

/* En pantallas compactas los formularios pasan de varias columnas a filas. */
@media (max-width: 760px) {
  [data-testid="stMain"] [data-testid="stColumn"] { min-width: min(100%, 250px); flex: 1 1 250px; }
  [data-testid="stMain"] [data-testid="stColumn"]:has(.ht-head) { flex-basis: 100%; }
  .block-container { padding-left: max(16px, env(safe-area-inset-left)); padding-right: max(16px, env(safe-area-inset-right)); padding-bottom: calc(40px + env(safe-area-inset-bottom)); }
}
@media (min-width: 761px) and (max-width: 1100px) {
  body:has([data-testid="stSidebar"]:is([data-collapsed="false"], [aria-expanded="true"])) [data-testid="stMain"] [data-testid="stColumn"] {
    min-width: min(100%, 250px); flex: 1 1 250px;
  }
  body:has([data-testid="stSidebar"]:is([data-collapsed="false"], [aria-expanded="true"])) [data-testid="stMain"] [data-testid="stColumn"]:has(.ht-head) { flex-basis: 100%; }
}
@media (hover: none) and (pointer: coarse) {
  [data-testid="stMain"] input, [data-testid="stMain"] textarea, [data-testid="stMain"] select { font-size: 16px !important; }
  [data-testid="stMain"] button, [data-testid="stSidebar"] button, [data-testid="stSidebar"] [data-testid="stPageLink"] a { min-height: 44px; }
}
/* Encabezado de Resumen en tablet: título arriba y botones lado a lado debajo. */
@media (min-width: 701px) and (max-width: 1100px) {
  [data-testid="stMain"] .st-key-resumen_head [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; }
  [data-testid="stMain"] .st-key-resumen_head [data-testid="stColumn"]:first-child { flex: 1 1 100% !important; min-width: 100% !important; }
  [data-testid="stMain"] .st-key-resumen_head [data-testid="stColumn"]:not(:first-child) { flex: 1 1 0 !important; min-width: 0 !important; }
}
/* Filas de indicadores (st.metric en columnas): dos por fila en el celular. */
@media (max-width: 760px) {
  [data-testid="stMain"] [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] [data-testid="stMetric"]) > [data-testid="stColumn"] {
    min-width: calc(50% - 8px) !important; flex: 1 1 calc(50% - 8px) !important;
  }
}
/* Alumnos en el celular: cada fila se muestra como tarjeta, sin desplazamiento lateral. */
@media (max-width: 700px) {
  [data-testid="stMain"] .st-key-tabla_alumnos { overflow-x: visible !important; }
  [data-testid="stMain"] .st-key-th_alumnos { display: none !important; }
  [data-testid="stMain"] .st-key-tabla_alumnos [data-testid="stHorizontalBlock"] {
    min-width: 0 !important; display: grid !important; grid-template-columns: 1fr 1fr; gap: 8px 14px !important; padding: 14px 16px !important;
  }
  [data-testid="stMain"] .st-key-tabla_alumnos [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { width: auto !important; flex: none !important; }
  [data-testid="stMain"] .st-key-tabla_alumnos [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:first-child,
  [data-testid="stMain"] .st-key-tabla_alumnos [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child { grid-column: 1 / -1; }
  [data-testid="stMain"] .st-key-tabla_alumnos [data-testid="stHorizontalBlock"] [data-testid="stHorizontalBlock"] {
    display: flex !important; padding: 0 !important; gap: 8px !important;
  }
}
@media (max-width: 360px) {
  .ht-kpis { grid-template-columns: 1fr; }
  .ht-kpi .v { font-size: 26px; }
}
"""
