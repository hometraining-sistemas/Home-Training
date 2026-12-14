"""Estilos y componentes visuales del panel, tomados del diseño de Figma
(fondo #0f1010, tarjetas #1a1c1d, borde #2c2f31, acento #d0ff00, tipografía Inter)."""
from html import escape

import streamlit as st
from lib.responsive import CSS as RESPONSIVE_CSS

# Inter se sirve desde static/ (server.enableStaticServing) con font-display: optional: si la fuente no
# está lista al primer pintado se usa la de respaldo y el texto ya no "salta" al llegar Inter (CLS).
# En las visitas siguientes viene de la caché y se ve Inter desde el inicio.
FONT_FACE = """
@font-face {
  font-family: 'Inter'; font-style: normal; font-weight: 100 900; font-display: optional;
  src: url('app/static/inter-latin.woff2') format('woff2');
  unicode-range: U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+0304, U+0308, U+0329,
    U+2000-206F, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD;
}
"""

CSS = FONT_FACE + """
:root {
  --bg: #f4f5f1; --card: #ffffff; --line: #dfe3da; --muted: #5b6669; --track: #eceee8; --text: #1a1c1d;
  --lime: #d0ff00; --lime-strong: #8db600; --lime-text: #3f5200; --lime-bg: #f0fbc0; --lime-line: #cfe66a; --ink: #1a1c1d;
  --amber: #b45309; --amber-bg: #fef3c7; --amber-line: #f5d98b;
  --red: #c81e1e; --red-bg: #fde8e8; --red-line: #f5b5b5;
  --green: #047857; --green-bg: #d7f5e6; --green-line: #9fe0c1;
  --shadow: 0 1px 2px rgba(26, 28, 29, 0.06);
}
/* El menú lateral se mantiene oscuro (marca) */
[data-testid="stSidebar"] {
  --bg: #0f1010; --card: #1a1c1d; --line: #2c2f31; --muted: #9ba3a6; --track: #242729; --text: #ffffff;
  --lime-text: #d0ff00; --lime-bg: #252f0d; --lime-strong: #d0ff00;
}
html, body, .stApp, button, input, textarea, select, p, label, h1, h2, h3, h4, li, td, th {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}
[data-testid="stIconMaterial"], .material-symbols-rounded, [class*="material-icons"] {
  font-family: 'Material Symbols Rounded', 'Material Icons' !important;
}
.stApp { background: var(--bg); color: var(--text); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stToolbarActions"], [data-testid="stMainMenu"], [data-testid="stAppDeployButton"], [data-testid="stDecoration"], footer, #MainMenu { display: none !important; }
/* Botón para volver a abrir el menú lateral cuando está oculto: siempre visible */
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] { display: flex !important; visibility: visible !important; }
[data-testid="stExpandSidebarButton"] button, [data-testid="stSidebarCollapsedControl"] button { color: var(--lime-text) !important; }
.block-container { padding: 32px 32px 48px; max-width: 1200px; }

/* La capa de carga nunca participa en el espacio vertical de la página. */
.st-key-transition { position: absolute !important; width: 0 !important; height: 0 !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important; }

/* Títulos */
h1 { font-size: 28px !important; font-weight: 700 !important; color: var(--text); letter-spacing: -0.01em; padding: 0 0 4px !important; }
h2, h3 { font-weight: 700 !important; color: var(--text); letter-spacing: -0.005em; }
h2 { font-size: 20px !important; } h3 { font-size: 16px !important; }
[data-testid="stCaptionContainer"], .stCaption { color: var(--muted); }

/* Barra lateral */
[data-testid="stSidebar"] { background: #0f1010; border-right: 1px solid var(--line); }
[data-testid="stSidebar"]:is([aria-expanded="true"], [data-collapsed="false"]) { width: 250px !important; min-width: 250px !important; }
[data-testid="stSidebarContent"] { padding: 4px 8px 8px; }
[data-testid="stSidebarNav"] { padding-top: 4px; }
[data-testid="stSidebarNavLink"] {
  border-radius: 10px; padding: 9px 12px; margin: 0 8px 4px; gap: 12px;
  color: var(--muted); font-size: 14px; font-weight: 500;
}
[data-testid="stSidebarNavLink"] span { color: inherit !important; }
[data-testid="stSidebarNavLink"]:hover { background: var(--card); color: var(--text); }
[data-testid="stSidebarNavLink"][aria-current="page"] { background: var(--lime-bg); color: var(--lime-text); font-weight: 600; }
[data-testid="stSidebarNavLink"][aria-current="page"] span { color: var(--lime-text) !important; }

/* Logo en la barra superior (menú cerrado): sobre fondo oscuro para que se lea en el tema claro */
img[data-testid="stHeaderLogo"] { background: #0f1010; border-radius: 10px; padding: 4px 10px; height: 36px; box-sizing: content-box; }

/* Menú lateral propio (páginas principales + «Más opciones») */
[data-testid="stSidebar"] [data-testid="stPageLink"] a {
  background: transparent; border: 0; border-radius: 10px; padding: 9px 12px; min-height: 40px; justify-content: flex-start; gap: 12px;
}
[data-testid="stSidebar"] [data-testid="stPageLink"] a p, [data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: var(--muted); font-size: 14px; font-weight: 500; }
[data-testid="stSidebar"] [data-testid="stPageLink"] a p { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; line-height: 1.25; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 2px; }
[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: var(--card); }
[data-testid="stSidebarCollapseButton"] button, [data-testid="stSidebarCollapseButton"] svg { color: var(--muted) !important; }
[data-testid="stSidebar"] [data-testid="stPageLink"] a:hover p, [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover span { color: var(--text); }
[data-testid="stSidebar"] [data-testid="stExpander"] { background: transparent; border: 0 !important; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary { color: var(--muted); font-size: 13px; padding: 8px 12px; }
[data-testid="stSidebar"] [data-testid="stExpander"] summary:hover { color: var(--text); }
[data-testid="stSidebar"] .stButton > button { background: transparent; border: 1px solid var(--line); color: var(--text); }

/* Botones */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, [data-testid="stPageLink"] a {
  border-radius: 10px; font-weight: 600; font-size: 14px; padding: 8px 16px; min-height: 40px;
  border: 1px solid var(--line); background: var(--card); color: var(--text);
}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover { border-color: var(--lime); color: var(--lime-text); }
button[kind="primary"], button[data-testid="stBaseButton-primary"], button[data-testid="stBaseButton-primaryFormSubmit"] {
  background: var(--lime) !important; color: var(--ink) !important; border-color: var(--lime) !important;
}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover { filter: brightness(0.93); color: var(--ink) !important; }

[data-testid="stMain"] [data-testid="stPageLink"] a { background: var(--lime); color: var(--ink); border-color: var(--lime); justify-content: center; }
[data-testid="stMain"] [data-testid="stPageLink"] a:hover { filter: brightness(0.93); }
[data-testid="stMain"] [data-testid="stPageLink"] a p { color: var(--ink); font-weight: 600; }

button[data-testid="stBaseButton-tertiary"] {
  background: transparent !important; border: 0 !important; color: var(--muted) !important;
  padding: 4px 8px 4px 0 !important; min-height: 32px; font-size: 13px; font-weight: 600;
}
button[data-testid="stBaseButton-tertiary"]:hover { color: var(--lime-text) !important; }

/* Campos */
[data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"], .stTextArea textarea,
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"], [data-testid="stTextAreaRootElement"] {
  background: var(--bg) !important; border: 1px solid var(--line) !important; border-radius: 10px !important;
}
[data-testid="stTextInputRootElement"]:focus-within, [data-testid="stNumberInputContainer"]:focus-within,
[data-testid="stTextAreaRootElement"]:focus-within { border-color: var(--lime-strong) !important; }
[data-testid="stWidgetLabel"] p { color: var(--muted); font-size: 12px; font-weight: 600; letter-spacing: 0.02em; }
[data-baseweb="input"] input, .stTextArea textarea { color: var(--text); font-size: 14px; }
.stTextInput label, .stTextArea label, .stSelectbox label, .stNumberInput label, .stDateInput label, .stMultiSelect label, .stRadio label {
  color: var(--muted); font-size: 12px; font-weight: 600;
}

/* Tarjetas: indicadores, formularios, paneles */
[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
[data-testid="stMetricLabel"] { color: var(--muted); font-size: 13px; font-weight: 500; }
[data-testid="stMetricValue"] { font-size: 32px; font-weight: 700; color: var(--text); }
[data-testid="stForm"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
[data-testid="stExpander"] { background: var(--card); border: 1px solid var(--line) !important; border-radius: 14px; }
[data-testid="stExpander"] summary { font-weight: 600; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }
/* Avisos con la paleta de la marca (en vez de los azules/verdes por defecto) */
[data-testid="stAlert"] { border-radius: 12px; border: 1px solid var(--line); background: var(--card); color: var(--text); }
[data-testid="stAlert"] [data-testid="stAlertContainer"] { color: var(--text); }
[data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) { background: var(--card); border-color: var(--line); }
[data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) { background: var(--green-bg); border-color: var(--green-line); }
[data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) { background: var(--amber-bg); border-color: var(--amber-line); }
[data-testid="stAlert"]:has([data-testid="stAlertContentError"]) { background: var(--red-bg); border-color: var(--red-line); }

/* Selectores, fechas y horas: mismo aspecto que los campos de texto */
[data-testid="stSelectbox"] [data-baseweb="select"] > div, [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
[data-testid="stDateInput"] [data-baseweb="input"], [data-testid="stTimeInput"] [data-baseweb="input"],
[data-testid="stTimeInput"] [data-baseweb="select"] > div, [data-testid="stSelectbox"] div[role="group"], [data-testid="stDateInputField"], [data-testid="stTimeInputTimeDisplay"] {
  background: var(--bg) !important; border: 1px solid var(--line) !important; border-radius: 10px !important;
}
[data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within, [data-testid="stDateInput"] [data-baseweb="input"]:focus-within, [data-testid="stSelectbox"] div[role="group"]:focus-within, [data-testid="stDateInputField"]:focus-within, [data-testid="stTimeInputTimeDisplay"]:focus-within { border-color: var(--lime-strong) !important; }
[data-testid="stDateInputField"], [data-testid="stTimeInputTimeDisplay"] { padding-left: 12px; min-height: 40px; align-items: center; }

/* Botones de formulario: la acción principal siempre en lima y a todo el ancho en celular */
.stFormSubmitButton > button { background: var(--lime) !important; color: var(--ink) !important; border-color: var(--lime-strong) !important; }
.stFormSubmitButton > button:hover { filter: brightness(0.93); color: var(--ink) !important; }
.stFormSubmitButton > button p { color: var(--ink) !important; }
@media (max-width: 640px) { .stFormSubmitButton > button, .stDownloadButton > button { width: 100%; } }

/* Etiquetas de selección múltiple más sobrias */
[data-baseweb="tag"] { background: var(--lime-bg) !important; border: 1px solid var(--lime-line); color: var(--lime-text) !important; }
[data-baseweb="tag"] span, [data-baseweb="tag"] svg { color: var(--lime-text) !important; fill: var(--lime-text) !important; }

/* Pestañas: separación uniforme bajo el título */
[data-testid="stTabs"] { margin-top: 8px; }
[data-testid="stTabs"] [role="tablist"] { gap: 8px; border-bottom: 1px solid var(--line); }
[data-testid="stTabs"] [role="tab"] { padding: 10px 12px; }
[data-testid="stTabs"] [role="tab"] { font-weight: 600; color: var(--muted); }
[data-testid="stTabs"] [role="tab"][aria-selected="true"] { color: var(--lime-text); }
[data-testid="stTabs"] [data-baseweb="tab-highlight"] { background: var(--lime-strong); }

/* Componentes propios */
.ht-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 16px; margin-bottom: 4px; }
.ht-title { font-size: 28px; font-weight: 700; color: var(--text); line-height: 1.2; margin: 0; }
.ht-sub { font-size: 14px; color: var(--muted); margin-top: 4px; }
.ht-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin: 20px 0; }
.ht-kpi { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; display: flex; flex-direction: column; gap: 6px; }
.ht-kpi .l { font-size: 13px; font-weight: 500; color: var(--muted); }
.ht-kpi .v { font-size: 32px; font-weight: 700; color: var(--text); line-height: 1.1; }
.ht-kpi .n { font-size: 12px; color: var(--muted); }
.ht-kpi .n.ok { color: var(--green); } .ht-kpi .n.warn { color: var(--amber); } .ht-kpi .n.bad { color: var(--red); }
.ht-card { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 20px; }
.ht-card-h { display: flex; align-items: center; justify-content: space-between; padding-bottom: 8px; }
.ht-card-h b { font-size: 16px; color: var(--text); }
.ht-row { display: flex; align-items: center; gap: 14px; padding: 14px 0; border-top: 1px solid var(--line); }
.ht-row:first-of-type { border-top: 0; }
.ht-letter { width: 38px; height: 38px; border-radius: 10px; background: var(--lime-bg); color: var(--lime-text); font-weight: 700; font-size: 16px; display: flex; align-items: center; justify-content: center; flex: none; }
.ht-avatar { width: 36px; height: 36px; border-radius: 99px; background: var(--track); color: var(--lime-text); font-weight: 600; font-size: 14px; display: flex; align-items: center; justify-content: center; flex: none; }
.ht-info { flex: 1; min-width: 0; }
.ht-info .a { font-size: 14px; font-weight: 600; color: var(--text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ht-info .b { font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ht-bar { width: 120px; height: 6px; border-radius: 3px; background: var(--track); overflow: hidden; flex: none; }
.ht-bar i { display: block; height: 6px; background: var(--lime-strong); }
.ht-bar.warn i { background: var(--amber); } .ht-bar.bad i { background: var(--red); }
.ht-count { font-size: 13px; font-weight: 600; color: var(--text); min-width: 44px; text-align: right; }
.ht-count.warn { color: var(--amber); } .ht-count.bad { color: var(--red); }
.ht-badge { padding: 4px 10px; border-radius: 99px; font-size: 12px; font-weight: 600; white-space: nowrap; flex: none; }
.ht-badge.warn { background: var(--amber-bg); color: var(--amber); } .ht-badge.bad { background: var(--red-bg); color: var(--red); }
.ht-badge.ok { background: var(--green-bg); color: var(--green); } .ht-badge.info { background: var(--lime-bg); color: var(--lime-text); }
.ht-empty { color: var(--muted); font-size: 13px; padding: 12px 0; }
.ht-strip { background: var(--lime-bg); border: 1px solid var(--lime-line); border-radius: 14px; padding: 16px 20px; display: flex; align-items: center; gap: 16px; margin-top: 20px; }
.ht-strip b { color: var(--text); font-size: 15px; } .ht-strip span { color: var(--muted); font-size: 12px; }
.ht-btn { background: var(--lime); color: var(--ink) !important; font-weight: 600; font-size: 14px; padding: 10px 16px; border-radius: 10px; text-decoration: none !important; white-space: nowrap; display: inline-block; }
.ht-btn:hover { filter: brightness(0.93); }
.ht-link { color: var(--lime-text); font-weight: 600; font-size: 13px; }
.ht-two { display: grid; grid-template-columns: minmax(0, 1fr) 420px; gap: 16px; }

@media (max-width: 900px) {
  .ht-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ht-two { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 640px) {
  .block-container { padding: 68px 16px 40px; }   /* deja libre la barra con el logo y el botón del menú */
  .ht-kpis { gap: 10px; } .ht-kpi { padding: 14px; } .ht-kpi .v { font-size: 26px; }
  .ht-bar { width: 64px; }
  .ht-strip { flex-direction: column; align-items: flex-start; }
  h1, .ht-title { font-size: 24px !important; }
}
"""


def inject_css():
    # st.html aplica el estilo al instante; st.markdown esperaba un módulo extra del navegador y mientras
    # tanto el contenido se veía con los márgenes de Streamlit y luego saltaba (CLS).
    st.html(f"<style>{CSS}{RESPONSIVE_CSS}</style>")


def _h(s) -> str:
    return escape(str(s))


def page_header(title: str, subtitle: str = "", action_html: str = ""):
    sub = f'<div class="ht-sub">{_h(subtitle)}</div>' if subtitle else ""
    st.markdown(f'<div class="ht-head"><div><h1 class="ht-title">{_h(title)}</h1>{sub}</div>{action_html}</div>',
                unsafe_allow_html=True)


def kpi_row(items):
    """items: lista de (etiqueta, valor, nota, tono) con tono en '', 'ok', 'warn', 'bad'."""
    cards = "".join(
        f'<div class="ht-kpi"><div class="l">{_h(l)}</div><div class="v">{_h(v)}</div>'
        f'<div class="n {t}">{_h(n)}</div></div>' for l, v, n, t in items)
    st.markdown(f'<div class="ht-kpis">{cards}</div>', unsafe_allow_html=True)


def tone_ocupacion(inscritos: int, cupos: int) -> str:
    if cupos and inscritos >= cupos:
        return "bad"
    if cupos and inscritos / cupos >= 0.85:
        return "warn"
    return ""


def bloque_row(letra: str, titulo: str, detalle: str, inscritos: int, cupos: int) -> str:
    tono = tone_ocupacion(inscritos, cupos)
    pct = min(100, round(100 * inscritos / cupos)) if cupos else 0
    return (f'<div class="ht-row"><div class="ht-letter">{_h(letra)}</div>'
            f'<div class="ht-info"><div class="a">{_h(titulo)}</div><div class="b">{_h(detalle)}</div></div>'
            f'<div class="ht-bar {tono}"><i style="width:{pct}%"></i></div>'
            f'<div class="ht-count {tono}">{inscritos}/{cupos}</div></div>')


def alerta_row(nombre: str, detalle: str, etiqueta: str, tono: str) -> str:
    return (f'<div class="ht-row"><div class="ht-avatar">{_h(nombre[:1].upper())}</div>'
            f'<div class="ht-info"><div class="a">{_h(nombre)}</div><div class="b">{_h(detalle)}</div></div>'
            f'<div class="ht-badge {tono}">{_h(etiqueta)}</div></div>')


def card(titulo: str, cuerpo_html: str, enlace: str = "") -> str:
    link = f'<span class="ht-link">{_h(enlace)}</span>' if enlace else ""
    return f'<div class="ht-card"><div class="ht-card-h"><b>{_h(titulo)}</b>{link}</div>{cuerpo_html}</div>'


LOADING_CSS = """
<style>
.ht-loading { padding: 12px 0; }
.ht-loading-label { color: #5b6669; font-size: 14px; margin-bottom: 24px; }
.ht-skeleton { position: relative; overflow: hidden; background: #e4e8df; border-radius: 8px; height: 16px; margin-bottom: 14px; }
.ht-skeleton::after { content: ""; position: absolute; inset: 0; transform: translateX(-100%); background: linear-gradient(100deg, transparent 20%, rgba(255,255,255,.75) 50%, transparent 80%); animation: ht-shimmer 1.4s linear infinite; }
.ht-skeleton-title { height: 30px; width: 36%; margin-bottom: 28px; }
.ht-skeleton-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; margin-bottom: 24px; }
.ht-skeleton-card { padding: 24px; border: 1px solid #dfe3da; border-radius: 14px; background: #fff; }
.ht-skeleton-value { height: 36px; width: 60%; }
.ht-skeleton-table { padding: 24px; border: 1px solid #dfe3da; border-radius: 14px; background: #fff; }
body:has(.ht-loading) .st-key-page_content,
body:has(.ht-loading) .st-key-page_content * { visibility: hidden !important; }
.ht-loading-page { position: fixed; inset: 0; z-index: 100; overflow-y: auto; background: #f4f5f1; padding: 0; }
.ht-loading-page-inner { box-sizing: border-box; width: 100%; max-width: 1200px; margin: 0 auto; padding: 32px 32px 48px; }
@media (min-width: 768px) {
  body:has([data-testid="stSidebar"]:is([aria-expanded="true"], [data-collapsed="false"])) .ht-loading-page { left: 250px; }
}
@media (max-width: 700px) {
  .ht-loading-page-inner { padding: 24px 18px; }
}
body:has(.ht-loading) .st-key-login_content { display: none; }
body:has(.ht-loading-shell) [data-testid="stSidebar"] { transition: none !important; }
.st-key-transition { gap: 0 !important; }
.st-key-transition:has([data-testid="stEmpty"]) { display: none; }
/* Evita que Streamlit atenúe el formulario y anime los elementos del render anterior. */
[data-stale="true"] { opacity: 1 !important; transition: none !important; }
/* La verificación ocupa el mismo espacio que el panel final, incluso si el
   formulario anterior todavía mantiene sus estilos de columnas en el navegador. */
.ht-loading-shell { padding: 0; position: fixed; inset: 0; z-index: 999990; display: grid; grid-template-columns: 250px minmax(0, 1fr); background: #f4f5f1; overflow-y: auto; color: #1a1c1d; text-align: left; }
.ht-loading-sidebar { background: #0f1010; padding: 36px 24px 24px; display: flex; flex-direction: column; min-height: 100dvh; box-sizing: border-box; }
.ht-loading-brand { color: #d0ff00; font-size: 19px; font-weight: 800; letter-spacing: .06em; line-height: 1.3; margin-bottom: 42px; }
.ht-loading-brand small { display: block; color: #9ba3a6; font-size: 11px; font-weight: 500; letter-spacing: .12em; margin-top: 6px; }
.ht-loading-nav { display: flex; align-items: center; gap: 12px; padding: 14px 10px; margin-bottom: 8px; border-radius: 10px; }
.ht-loading-nav:first-child { background: #252f0d; }
.ht-loading-sidebar .ht-skeleton { background: #292e27; margin: 0; height: 12px; width: 112px; }
.ht-loading-sidebar .ht-skeleton::after { background: linear-gradient(100deg, transparent 20%, rgba(255,255,255,.1) 50%, transparent 80%); }
.ht-loading-sidebar .ht-loading-nav-icon { width: 20px; height: 20px; border-radius: 5px; flex-shrink: 0; }
.ht-loading-account { margin-top: auto; padding: 28px 10px 8px; display: flex; gap: 12px; align-items: center; }
.ht-loading-sidebar .ht-loading-avatar { width: 34px; height: 34px; border-radius: 50%; flex-shrink: 0; }
.ht-loading-main { width: 100%; max-width: 1200px; box-sizing: border-box; padding: 44px 32px; margin: 0 auto; }
.ht-loading-topbar { display: flex; justify-content: space-between; align-items: center; gap: 20px; margin-bottom: 36px; }
.ht-loading-topbar .ht-loading-label { margin: 0; font-size: 13px; display: flex; align-items: center; gap: 8px; }
.ht-loading-dot { width: 7px; height: 7px; background: #8db600; border-radius: 50%; flex-shrink: 0; }
.ht-loading-context { font-size: 12px; color: #5b6669; }
.ht-loading-panels { display: grid; grid-template-columns: 1.4fr 1fr; gap: 20px; }
.ht-loading-table-row { display: flex; align-items: center; gap: 16px; padding: 18px 0; border-top: 1px solid #eceee8; }
.ht-loading-table-row .ht-skeleton { margin: 0; }
.ht-loading-table-row .ht-loading-avatar { width: 34px; height: 34px; flex-shrink: 0; }
.ht-loading-table-row .ht-loading-row-text { width: 65%; }
@media (max-width: 900px) {
  .ht-loading-shell { grid-template-columns: 250px minmax(0, 1fr); }
  .ht-loading-main { padding: 32px 24px; }
  .ht-loading-shell .ht-skeleton-grid { grid-template-columns: repeat(2, 1fr); }
  .ht-loading-panels { grid-template-columns: 1fr; }
}
@media (max-width: 600px) {
  .ht-loading-shell { grid-template-columns: 1fr; }
  .ht-loading-sidebar { display: none; }
  .ht-loading-main { padding: 28px 18px; }
  .ht-loading-topbar { flex-direction: column; align-items: flex-start; gap: 8px; margin-bottom: 28px; }
  .ht-loading-shell .ht-skeleton-card { padding: 18px; }
}
@keyframes ht-shimmer { to { transform: translateX(100%); } }
@media (max-width: 700px) { .ht-skeleton-grid { grid-template-columns: repeat(2, 1fr); } }
@media (prefers-reduced-motion: reduce) { .ht-skeleton::after { animation: none; } }
</style>
"""


_LOGO_URI = None


def logo_img(width=220, cls="ht-logo"):
    """Logo incrustado con su tamaño reservado: aparece sin otra descarga y sin mover el contenido."""
    height = round(width * 220 / 387)
    return f'<img class="{cls}" src="{_logo_uri()}" width="{width}" height="{height}" alt="Home Training">'


def _logo_uri():
    """Logo en base64 (una sola lectura por proceso) para mostrarlo sin esperar otra descarga."""
    global _LOGO_URI
    if _LOGO_URI is None:
        import base64
        from pathlib import Path
        data = (Path(__file__).resolve().parents[1] / "assets" / "logo.webp").read_bytes()
        _LOGO_URI = "data:image/webp;base64," + base64.b64encode(data).decode()
    return _LOGO_URI


SPLASH_CSS = """
<style>
.ht-splash { position: fixed; inset: 0; z-index: 999999; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 26px;
  background: radial-gradient(circle at 50% 42%, #242b18 0%, #121411 55%, #0b0c0a 100%); }
.ht-splash-logo { position: relative; width: min(62vw, 320px); aspect-ratio: 387 / 220; animation: ht-splash-breathe 2.4s ease-in-out infinite; }
.ht-splash-logo img { width: 100%; height: 100%; display: block; filter: drop-shadow(0 0 18px rgba(208, 255, 0, .18)); }
/* El destello solo recorre la forma del logo gracias a la máscara. */
.ht-splash-shine { position: absolute; inset: 0; pointer-events: none;
  background: linear-gradient(115deg, transparent 30%, rgba(255,255,255,.0) 40%, rgba(255,255,255,.95) 50%, rgba(208,255,0,.55) 54%, transparent 66%);
  background-size: 260% 100%; background-repeat: no-repeat; animation: ht-splash-sweep 1.8s ease-in-out infinite;
  -webkit-mask: var(--logo) center / contain no-repeat; mask: var(--logo) center / contain no-repeat; }
.ht-splash-spark { position: absolute; width: 14px; height: 14px; color: #d0ff00; opacity: 0; animation: ht-splash-twinkle 1.8s ease-in-out infinite; }
.ht-splash-spark::before { content: "✦"; font-size: 14px; line-height: 1; text-shadow: 0 0 8px rgba(208,255,0,.9); }
.ht-splash-spark.s1 { top: 4%; left: 40%; animation-delay: .1s; }
.ht-splash-spark.s2 { top: 30%; right: -4%; animation-delay: .6s; }
.ht-splash-spark.s3 { bottom: 8%; left: 4%; animation-delay: 1.1s; }
.ht-splash-spark.s4 { bottom: -6%; right: 30%; animation-delay: 1.5s; }
.ht-splash-label { color: #e6edd9; font: 500 15px system-ui, sans-serif; letter-spacing: .02em; }
.ht-splash-bar { width: min(52vw, 220px); height: 3px; border-radius: 99px; background: rgba(255,255,255,.12); overflow: hidden; }
.ht-splash-bar::after { content: ""; display: block; width: 40%; height: 100%; border-radius: 99px; background: #d0ff00; animation: ht-splash-bar 1.3s ease-in-out infinite; }
@keyframes ht-splash-sweep { 0% { background-position: 130% 0; } 100% { background-position: -30% 0; } }
@keyframes ht-splash-twinkle { 0%, 100% { opacity: 0; transform: scale(.4) rotate(0deg); } 45% { opacity: 1; transform: scale(1.15) rotate(25deg); } }
@keyframes ht-splash-breathe { 0%, 100% { transform: scale(1); } 50% { transform: scale(1.025); } }
@keyframes ht-splash-bar { 0% { transform: translateX(-110%); } 100% { transform: translateX(260%); } }
@media (prefers-reduced-motion: reduce) {
  .ht-splash-logo, .ht-splash-shine, .ht-splash-spark, .ht-splash-bar::after { animation: none; }
  .ht-splash-spark { opacity: .8; }
}
</style>
"""


def brand_splash(label="Preparando tu panel…"):
    """Pantalla de carga tras iniciar sesión: logo con destellos que lo recorren."""
    logo = _logo_uri()
    sparks = "".join(f'<span class="ht-splash-spark s{i}"></span>' for i in range(1, 5))
    # Mantiene las clases ht-loading para ocultar el formulario y el panel mientras carga.
    return (LOADING_CSS + SPLASH_CSS + '<div class="ht-loading ht-loading-shell ht-splash" role="status" aria-live="polite" aria-busy="true">'
            f'<div class="ht-splash-logo" style="--logo:url({logo})"><img src="{logo}" alt="Home Training">'
            f'<span class="ht-splash-shine" aria-hidden="true"></span>{sparks}</div>'
            f'<div class="ht-splash-bar" aria-hidden="true"></div><div class="ht-splash-label">{escape(label)}</div></div>')


def loading_skeleton(label="Cargando…", full_panel=False):
    cards = ''.join('<div class="ht-skeleton-card"><div class="ht-skeleton"></div><div class="ht-skeleton ht-skeleton-value"></div></div>' for _ in range(4))
    rows = '<div class="ht-skeleton"></div>' * 5
    if full_panel:
        nav = ''.join('<div class="ht-loading-nav"><div class="ht-skeleton ht-loading-nav-icon"></div><div class="ht-skeleton"></div></div>' for _ in range(5))
        table_rows = ''.join('<div class="ht-loading-table-row"><div class="ht-skeleton ht-loading-avatar"></div><div class="ht-skeleton ht-loading-row-text"></div></div>' for _ in range(4))
        panel = '<div class="ht-skeleton-table"><div class="ht-skeleton" style="width:45%;margin-bottom:24px"></div>' + table_rows + '</div>'
        return (LOADING_CSS + '<div class="ht-loading ht-loading-shell" role="status" aria-live="polite" aria-busy="true">'
                '<aside class="ht-loading-sidebar" aria-hidden="true"><div class="ht-loading-brand">HOME TRAINING<small>PANEL DE GESTIÓN</small></div>'
                f'<div>{nav}</div><div class="ht-loading-account"><div class="ht-skeleton ht-loading-avatar"></div><div class="ht-skeleton"></div></div></aside>'
                '<div class="ht-loading-main"><div class="ht-loading-topbar"><span class="ht-loading-context">HOME TRAINING · Gestión</span>'
                f'<div class="ht-loading-label"><span class="ht-loading-dot"></span>{escape(label)}</div></div>'
                '<div aria-hidden="true"><div class="ht-skeleton ht-skeleton-title"></div><div class="ht-skeleton" style="width:50%;margin-bottom:32px"></div>'
                f'<div class="ht-skeleton-grid">{cards}</div><div class="ht-loading-panels">{panel}{panel}</div></div></div></div>')
    return (LOADING_CSS + '<div class="ht-loading ht-loading-page" role="status" aria-live="polite" aria-busy="true"><div class="ht-loading-page-inner">'
            f'<div class="ht-loading-label">{escape(label)}</div><div aria-hidden="true">'
            '<div class="ht-skeleton ht-skeleton-title"></div>'
            f'<div class="ht-skeleton-grid">{cards}</div><div class="ht-skeleton-table">{rows}</div></div></div></div>')
