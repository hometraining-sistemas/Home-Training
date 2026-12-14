import streamlit as st

from lib.auth import db, is_admin
from lib.ui import page_header
from lib.service_ui import load_catalog, missing_migration, services_manager, service_schedule, manual_enrollment

if not is_admin():
    st.error('Esta sección está disponible para el administrador.')
    st.stop()

sb = db()
page_header('Servicios extra', 'Box, Yoga, Recovery y otros: precio, horarios, inscripciones por WhatsApp, asistencia y pagos')
with st.container(horizontal=True):
    if st.button('Crear mensaje de WhatsApp', icon=':material/chat:'):
        st.session_state['registration_section'] = 'Crear mensaje'
        st.switch_page('views/inscripciones.py')
    if st.button('Cobrar servicios', icon=':material/payments:'):
        st.session_state['payments_section'] = 'Planilla'
        st.switch_page('views/planes_pagos.py')
if '_service_flash' in st.session_state:
    st.success(st.session_state.pop('_service_flash'))

catalog = load_catalog(sb)
# Sin st.stop(): la página debe terminar normalmente para que app.py retire la capa de carga.
if catalog is None:
    missing_migration()
else:
    section = st.segmented_control('Servicios', ['Servicios y precios', 'Horarios', 'Inscribir manualmente'],
                                   default='Servicios y precios', key='services_section') or 'Servicios y precios'
    if section == 'Servicios y precios':
        services_manager(sb, catalog)
    elif section == 'Horarios':
        service_schedule(sb, catalog)
    else:
        manual_enrollment(sb, catalog)
st.caption('Flujo: 1) crea el servicio y sus horarios · 2) Inscripciones WhatsApp → Crear mensaje, elige el servicio · '
           '3) Pegar listas con las respuestas · 4) Asistencia muestra la clase con su nombre · 5) Pagos → Planilla → elige el servicio.')
