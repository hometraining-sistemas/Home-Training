import streamlit as st

CSS = """<style>
.st-key-payments_workspace .ht-kpi .v { font-size: clamp(22px, 2vw, 30px); }
.st-key-payments_workspace .ht-kpi .l { font-size: 14px; }
[class*="st-key-payment_row_"] { padding: 14px 18px; background: #fff; border: 1px solid #dfe3da; border-radius: 12px; }
.pay-person { font-size: 17px; font-weight: 650; color: #243115; line-height: 1.5; overflow-wrap: anywhere; }
.pay-concept { font-size: 14px; color: #58634f; line-height: 1.5; overflow-wrap: anywhere; }
.pay-meta { font-size: 12px; color: #687363; line-height: 1.5; margin-top: 3px; }
.pay-value { font-size: 19px; font-weight: 700; color: #243115; line-height: 1.5; }
.pay-value.void { color: #75806c; text-decoration: line-through; }
.pay-status { display: inline-block; font-size: 12px; font-weight: 600; padding: 3px 8px; border-radius: 6px; }
.pay-status.paid { color: #276439; background: #e5f4e4; }
.pay-status.pending { color: #8c5c0b; background: #fff0bd; }
.pay-status.void { color: #687263; background: #edf0e8; }
.pay-result { font-size: 14px; color: #58634f; padding: 0 0 8px; }
[class*="st-key-payment_actions_"] [data-testid="stPopover"] button { color: #a82920 !important; background: #fff1ef !important; border-color: #efb9b1 !important; }
[class*="st-key-payment_actions_"] button p { color: #a82920 !important; }
[class*="st-key-payment_buttons_"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 8px !important; }
[class*="st-key-payment_buttons_"] [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; }
.pay-annual-wrap { max-width: 100%; overflow-x: auto; border: 1px solid #dfe3da; border-radius: 12px; background: #fff; }
.pay-annual { width: 100%; min-width: 1150px; border-collapse: collapse; font-size: 13px; }
.pay-annual th { background: #eef1e7; color: #5a6750; padding: 12px 10px; text-align: center; font-size: 12px; white-space: nowrap; }
.pay-annual td { border-top: 1px solid #e6ebdf; padding: 12px 9px; text-align: center; }
.pay-annual td:first-child, .pay-annual th:first-child { text-align: left; min-width: 180px; position: sticky; left: 0; background: #fff; z-index: 1; }
.pay-annual th:first-child { background: #eef1e7; }
.pay-annual td:first-child { font-weight: 600; }
.pay-annual td:last-child { font-weight: 600; white-space: nowrap; }
.pay-cell { display: inline-block; border-radius: 6px; padding: 4px 7px; font-size: 11px; font-weight: 600; white-space: nowrap; }
.pay-cell.paid { background: #e5f4e4; color: #276439; }
.pay-cell.pending, .pay-cell.mixed { background: #fff0bd; color: #8c5c0b; }
.pay-cell.empty { color: #7c8774; }
.pay-legend { display: flex; flex-wrap: wrap; gap: 12px; font-size: 13px; color: #58634f; margin-bottom: 12px; }
/* Indicadores compactos con color por significado. */
.pay-kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px; margin: 8px 0 14px; }
.pay-kpi { border-radius: 12px; padding: 10px 14px; border: 1px solid var(--line); background: var(--card); border-left-width: 5px; }
.pay-kpi .l { font-size: 12px; font-weight: 600; color: var(--muted); }
.pay-kpi .v { font-size: 22px; font-weight: 750; line-height: 1.25; color: var(--text); }
.pay-kpi .n { font-size: 11px; color: var(--muted); overflow-wrap: anywhere; }
.pay-kpi.paid { border-left-color: #2f9e44; background: linear-gradient(90deg, #e9f8ec, var(--card) 70%); }
.pay-kpi.paid .v { color: #1f7a35; }
.pay-kpi.owed { border-left-color: #e8a400; background: linear-gradient(90deg, #fff4d1, var(--card) 70%); }
.pay-kpi.owed .v { color: #9a5b00; }
.pay-kpi.people { border-left-color: #8db600; background: linear-gradient(90deg, #f2fbd2, var(--card) 70%); }
.pay-kpi.info { border-left-color: #26351a; }
/* Selector de actividad: oscuro con el elegido en lima. */
.st-key-payments_scope_bar [data-testid="stButtonGroup"] button { min-height: 34px; padding: 4px 14px !important; }
.st-key-payments_scope_bar [data-testid="stButtonGroup"] button[aria-checked="true"], .st-key-payments_scope_bar [data-testid="stButtonGroup"] button[kind*="Active"] { background: #26351a !important; border-color: #26351a !important; }
.st-key-payments_scope_bar [data-testid="stButtonGroup"] button[aria-checked="true"] p, .st-key-payments_scope_bar [data-testid="stButtonGroup"] button[kind*="Active"] p { color: #d0ff00 !important; font-weight: 650; }
/* Resumen por actividad. */
.pay-breakdown-title { font-size: 15px; font-weight: 700; color: var(--text); margin: 6px 0 4px; }
[class*="st-key-pay_breakdown_"] { padding: 8px 14px !important; border-left: 5px solid #8db600 !important; border-radius: 12px !important; background: var(--card); }
.pay-act { font-size: 16px; font-weight: 700; color: #26351a; }
.pay-act-mode { font-size: 12px; color: var(--muted); }
.pay-act-row { display: grid; grid-template-columns: minmax(0, 1.6fr) minmax(0, 1fr) minmax(0, 1fr); gap: 10px; align-items: center; }
.pay-mini { font-size: 11px; color: var(--muted); line-height: 1.3; }
.pay-mini b { display: block; }
.pay-mini b { font-size: 16px; }
.pay-mini.paid b { color: #1f7a35; } .pay-mini.owed b { color: #9a5b00; }
.st-key-payments_workspace [data-testid="stMetric"] { padding: 6px 10px; border-radius: 10px; background: var(--card); border: 1px solid var(--line); }
.st-key-payments_workspace [data-testid="stMetricValue"] { font-size: 20px; }
@media (max-width: 900px) { .pay-kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 1100px) {
  [class*="st-key-payment_row_"]:not([class*="st-key-payment_row_plan_"]) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] { display: grid !important; grid-template-columns: minmax(0, 1fr) auto; align-items: start; gap: 16px !important; }
  [class*="st-key-payment_row_"]:not([class*="st-key-payment_row_plan_"]) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { min-width: 0 !important; width: auto !important; }
  [class*="st-key-payment_row_"]:not([class*="st-key-payment_row_plan_"]) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] > [data-testid="stVerticalBlock"] { height: auto !important; }
  [class*="st-key-payment_row_"]:not([class*="st-key-payment_row_plan_"]) > [data-testid="stLayoutWrapper"] > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:last-child { grid-column: 1 / -1; }
}
@media (max-width: 700px) {
  .st-key-payments_workspace > [data-testid="stElementContainer"] [data-testid="stButtonGroup"] > [role="radiogroup"] { display: grid !important; grid-template-columns: repeat(2, minmax(0, 1fr)); width: 100% !important; max-width: none !important; gap: 6px; }
  .st-key-payments_workspace > [data-testid="stElementContainer"] [data-testid="stButtonGroup"] button { border-radius: 8px !important; width: 100% !important; max-width: none !important; min-height: 44px; padding: 6px !important; }

  .st-key-payments_workspace > [data-testid="stElementContainer"] [data-testid="stButtonGroup"] button p { white-space: normal !important; overflow: visible !important; text-overflow: clip !important; }
  [class*="st-key-payment_row_"] { padding: 12px; }
  .pay-person { font-size: 17px; }
  .pay-annual td:first-child, .pay-annual th:first-child { min-width: 130px; max-width: 150px; }
}
</style>"""


def inject_payment_css():
    st.markdown(CSS, unsafe_allow_html=True)
