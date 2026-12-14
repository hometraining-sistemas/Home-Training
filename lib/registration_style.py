"""Estilos del flujo de mensajes y revisión de inscritos."""
import streamlit as st

CSS = """
<style>
.st-key-registration_workspace { padding-bottom: 140px; }
.st-key-registration_toolbar { margin: 0 0 16px; gap: 10px; }
.st-key-registration_workspace [data-testid="stSegmentedControl"] { margin-bottom: 16px; }
.st-key-registration_workspace [data-testid="stSegmentedControl"] button { min-height: 42px; }
.st-key-registration_message_settings, .st-key-registration_capacity_editor,
.st-key-registration_message_preview, [class*="st-key-registration_group_"] {
  background: #fff; border: 1px solid #dfe3da; border-radius: 16px; padding: 22px;
}
.st-key-registration_workspace [data-testid="stTextAreaRootElement"],
.st-key-registration_workspace [data-testid="stSelectbox"] [data-baseweb="select"] > div {
  background: #fff !important;
}
.st-key-registration_workspace [data-testid="InputInstructions"] { display: none; }
.st-key-registration_workspace [data-testid="stTextArea"] textarea { font-size: 15px; line-height: 1.6; }
.st-key-registration_capacity_editor [data-testid="stForm"],
.st-key-registration_workspace [data-testid="stForm"]:has([data-testid="stTextArea"]) { padding: 0; border: 0; background: transparent; }
.reg-eyebrow { font-size: 10px; font-weight: 700; color: #687363; letter-spacing: .08em; margin-bottom: 5px; }
.reg-section-title { margin: 0 0 8px; padding: 0 !important; }
.reg-muted { color: #657063; font-size: 12px; line-height: 1.5; }
.reg-capacity-name { font-weight: 600; color: #1a1c1d; font-size: 14px; }
.reg-empty { text-align: center; padding: 38px 16px; color: #5b6669; border: 1px dashed #d5dccd; border-radius: 16px; background: #f8faf5; }
.reg-empty-icon { display: inline-flex; align-items: center; justify-content: center; width: 42px; height: 42px; border-radius: 12px; background: #edf5d9; color: #526d12; font-size: 26px; margin-bottom: 10px; }
.reg-empty h3 { margin: 0 0 8px; }
.reg-empty p { font-size: 14px; line-height: 1.7; margin: 0; }
.reg-summary { display: flex; align-items: center; flex-wrap: wrap; gap: 24px; margin: 0 0 20px; padding: 20px 24px; background: #eff5e5; border: 1px solid #d9e6c3; border-radius: 14px; }
.reg-summary > div { display: flex; flex-direction: column; gap: 2px; }
.reg-summary strong { font-size: 25px; font-weight: 700; color: #31490b; line-height: 1.2; }
.reg-summary span { font-size: 12px; color: #526044; }
.reg-summary .reg-review-pending { background: #fff4dd; border: 1px solid #eed7a8; border-radius: 10px; padding: 10px 14px; }
.reg-summary .reg-review-pending strong, .reg-summary .reg-review-pending span { color: #986014; }
.reg-summary .reg-review-ready strong { color: #31490b; }
.reg-summary-note { margin-left: auto; }
.reg-group-heading { display: flex; gap: 14px; justify-content: space-between; align-items: flex-start; }
.reg-group-heading h3 { font-size: 18px !important; margin: 0 0 6px; padding: 0 !important; }
.reg-group-heading p { font-size: 12px; color: #657063; margin: 0 0 10px; }
.reg-tag { padding: 5px 10px; background: #f1f3ed; color: #5b6669; border-radius: 7px; font-size: 11px; font-weight: 600; white-space: nowrap; }
[class*="st-key-registration_group_"] [data-testid="stExpander"] { background: #f8faf5; }
[class*="st-key-registration_person_"] { padding: 10px 14px; background: #fff; border: 1px solid #e3e8dc; border-radius: 10px; }
[class*="st-key-registration_person_"]:has(.reg-row-pending) { border-left: 3px solid #cb9b36; background: #fffdf5; }
[class*="st-key-registration_person_"]:has(.reg-row-duplicate) { background: #fff8dc; border-color: #e8bf51; border-left: 3px solid #d5a526; }
[class*="st-key-registration_person_"] [data-testid="stAlert"] { background: #fff0b8 !important; border: 1px solid #e8c65e !important; border-radius: 8px; padding: 8px 12px; margin: 0; }
[class*="st-key-registration_person_"] [data-testid="stAlert"] p { font-size: 14px; line-height: 1.5; color: #77520d; }
[class*="st-key-registration_person_"] [data-testid="stVerticalBlock"] { gap: 6px; }
[class*="st-key-registration_person_"] [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .reg-row-ready),
[class*="st-key-registration_person_"] [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .reg-row-pending),
[class*="st-key-registration_person_"] [data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] .reg-row-duplicate) { height: 0; }
.reg-person-name { font-weight: 600; font-size: 15px; color: #1a1c1d; overflow-wrap: anywhere; }
.reg-person-status { display: inline-block; font-size: 11px; line-height: 1.5; }
.reg-status-warn { color: #986014; }
.reg-compact-person { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; line-height: 1.5; }
.reg-compact-person strong { font-size: 17px; font-weight: 600; color: #243115; }
.reg-inline-state { font-size: 12px; color: #62744a; background: #eef4e6; border-radius: 5px; padding: 2px 6px; }
.reg-left { font-size: 12px; border-radius: 5px; padding: 2px 6px; margin-left: 6px; white-space: nowrap; }
.reg-left-ok { background: #eef4e6; color: #3f5200; }
.reg-left-warn { background: #fff0c1; color: #986014; }
.reg-step-title { display: flex; align-items: center; gap: 10px; font-size: 17px; font-weight: 700; color: #1a1c1d; margin: 18px 0 2px; }
.reg-step-title span { width: 26px; height: 26px; border-radius: 99px; background: #d0ff00; color: #1a1c1d; display: inline-flex; align-items: center; justify-content: center; font-size: 13px; }
.reg-wa { font-size: 11px; color: #657063; text-transform: uppercase; letter-spacing: .04em; }
.reg-wa-name { font-size: 17px; font-weight: 700; color: #243115; overflow-wrap: anywhere; }
.reg-hint { font-size: 12px; color: #986014; margin-top: 2px; }
[class*="st-key-registration_class_"] { background: #fff; border: 1px solid #dfe3da; border-radius: 14px; padding: 14px 16px; gap: 0 !important; margin-bottom: 4px; }
[class*="st-key-registration_class_"] [class*="st-key-registration_person_"] { border: 0; border-top: 1px solid #eef0ea; border-radius: 0; padding: 6px 2px; background: transparent; }
[class*="st-key-registration_class_"] [class*="st-key-registration_person_"]:has(.reg-row-duplicate) { background: #fffbea; border-left: 0; }
.reg-class-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; flex-wrap: wrap; padding-bottom: 8px; }
.reg-class-head b { font-size: 16px; color: #1a1c1d; } .reg-class-head span { margin-left: 8px; font-size: 13px; color: #657063; }
.reg-class-count { font-size: 13px; font-weight: 600; color: #3f5200; background: #f0fbc0; border-radius: 99px; padding: 3px 10px; }
.reg-line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 15px; line-height: 1.5; }
.reg-line strong { color: #1a1c1d; font-weight: 600; }
.reg-line-muted strong { color: #8a9387; text-decoration: line-through; }
.reg-num { color: #8a9387; font-size: 13px; min-width: 18px; text-align: right; }
.reg-pill { font-size: 11px; font-weight: 600; border-radius: 99px; padding: 2px 8px; }
.reg-pill-new { background: #d7f5e6; color: #047857; } .reg-pill-done { background: #eceee8; color: #4d5a4f; }
.reg-pill-muted { background: #f3f4f1; color: #8a9387; } .reg-pill-warn { background: #fff0c1; color: #986014; }
.reg-line-extra { font-size: 12px; color: #8a9387; }
[class*="st-key-registration_class_"] [data-testid="stAlert"] { background: transparent !important; border: 0 !important; padding: 0 0 0 26px !important; }
[class*="st-key-registration_class_"] [data-testid="stAlert"] > div { padding: 0 !important; background: transparent !important; }
[class*="st-key-registration_class_"] [data-testid="stAlert"] p { font-size: 12.5px !important; color: #986014 !important; }
[class*="st-key-registration_class_"] [data-testid="stPopover"] button { min-height: 34px !important; font-size: 13px; }
.reg-plan { display: inline-flex; align-items: center; gap: 6px; margin-left: 4px; font-size: 12px; color: #3f5200; }
.reg-plan-n { font-weight: 700; min-width: 34px; text-align: right; }
.reg-bar { width: 70px; height: 6px; border-radius: 3px; background: #eceee8; overflow: hidden; display: inline-block; }
.reg-bar i { display: block; height: 6px; background: #8db600; }
.reg-plan.warn, .reg-plan.warn .reg-plan-n { color: #986014; } .reg-plan.warn .reg-bar i { background: #d39a1c; }
.reg-plan-u { color: #8a9387; font-size: 11px; }
.st-key-registration_detected { background: #f8faf5; border: 1px dashed #d5dccd; border-radius: 14px; padding: 14px 16px; margin-top: 18px; gap: 6px !important; }
.reg-detected-title { font-size: 14px; font-weight: 700; color: #1a1c1d; }
[class*="st-key-registration_list_"] { background: #fff; border: 1px solid #e3e8dc; border-radius: 10px; padding: 6px 12px; }
.reg-list-line { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 14px; }
.reg-list-line span:last-child { color: #657063; font-size: 13px; }
.reg-list-icon.warn { background: #fff0c1 !important; color: #986014 !important; }
.reg-list-icon { width: 20px; height: 20px; border-radius: 99px; background: #d7f5e6; color: #047857; display: inline-flex; align-items: center; justify-content: center; font-size: 12px; font-weight: 700; }
.reg-compact-context { color: #58634f; font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
[class*="st-key-registration_person_"] [data-testid="stPopover"] button { min-height: 42px; font-size: 14px; padding: 6px 10px; border-color: #e5e9df; background: #f8faf5; }
[class*="st-key-registration_person_"] [data-testid="stSelectbox"] label p { font-size: 11px; letter-spacing: 0; }
[class*="st-key-registration_person_"] [data-testid="stCaptionContainer"] { margin: 0; }
[class*="st-key-registration_person_"]:has(.reg-row-pending) .reg-inline-state { background: #fff0c1; color: #986014; }
[class*="st-key-registration_booking_actions_"] [data-testid="stPopover"] button { background: #fff1ef !important; border-color: #efb2aa !important; color: #a82921 !important; }
[class*="st-key-registration_booking_actions_"] [data-testid="stPopover"] button p { color: #a82921 !important; }
[class*="st-key-registration_row_buttons_"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 8px !important; }
[class*="st-key-registration_row_buttons_"] [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; }
.st-key-registration_actions { position: fixed !important; bottom: 0; right: 0; left: 0; width: auto !important; z-index: 900;
  background: #fff; border-top: 1px solid #dfe3da; box-shadow: 0 -8px 28px rgba(30,40,20,.06);
  padding: 16px max(32px, calc((100vw - 1200px) / 2)) calc(16px + env(safe-area-inset-bottom)); }
.reg-action-count { font-size: 15px; font-weight: 700; color: #243115; margin-bottom: 3px; }
.st-key-registration_actions button { min-height: 46px !important; }
.st-key-registration_actions button:disabled { background: #e7ebdf !important; color: #69745e !important; border-color: #d9e0cf !important; }
.st-key-registration_actions button:disabled p { color: #69745e !important; }
body:has(.ht-loading) .st-key-registration_actions { visibility: hidden !important; }
@media (min-width: 768px) {
  body:has([data-testid="stSidebar"]:is([aria-expanded="true"], [data-collapsed="false"])) .st-key-registration_actions { left: 250px; padding-left: max(32px, calc((100vw - 250px - 1200px) / 2 + 32px)); padding-right: max(32px, calc((100vw - 250px - 1200px) / 2 + 32px)); }
}
@media (max-width: 700px) {
  .st-key-registration_workspace { padding-bottom: 150px; }
  .st-key-registration_message_settings, .st-key-registration_capacity_editor,
  .st-key-registration_message_preview, [class*="st-key-registration_group_"] { padding: 16px; }
  [class*="st-key-registration_person_"] { padding: 10px 12px; }
  .reg-summary { gap: 18px; padding: 16px; }
  .reg-summary strong { font-size: 22px; }
  .reg-summary span { font-size: 11px; }
  .reg-summary .reg-review-pending { background: #fff4dd; border: 1px solid #eed7a8; border-radius: 10px; padding: 10px 14px; }
.reg-summary .reg-review-pending strong, .reg-summary .reg-review-pending span { color: #986014; }
.reg-summary .reg-review-ready strong { color: #31490b; }
.reg-summary-note { display: none; }
  .st-key-registration_actions { padding: 12px 16px calc(12px + env(safe-area-inset-bottom)); }
  .st-key-registration_actions [data-testid="stHorizontalBlock"] { gap: 8px; flex-direction: column !important; align-items: stretch !important; }
  .st-key-registration_actions [data-testid="stColumn"] { min-width: 100% !important; width: 100% !important; flex: 1 1 auto !important; }
  .reg-action-count { font-size: 14px; }
  .st-key-registration_actions .reg-muted { display: none; }
  .st-key-registration_capacity_editor [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; }
  .st-key-registration_capacity_editor [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; }
  .st-key-registration_capacity_editor [data-testid="stColumn"]:first-child { flex: 2 1 0 !important; }
}
</style>
"""


def inject_registration_css():
    st.markdown(CSS, unsafe_allow_html=True)
