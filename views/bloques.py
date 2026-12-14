import streamlit as st

from lib.auth import db, is_admin
from lib.ui import page_header
from lib.service_ui import load_catalog, missing_migration, service_schedule
from lib.schedule_ui import openbox_schedule, personal_schedule

if not is_admin():
    st.error('Esta sección está disponible para el administrador.')
    st.stop()

page_header('Horarios y actividades', 'Organiza la semana, activa horarios y programa clases por fecha')
section = st.segmented_control('Programación', ['OpenBox', 'Servicios extra', 'Personalizados'], default='OpenBox', key='schedule_section')
with st.container(key='schedule_workspace'):
    if section == 'OpenBox':
        openbox_schedule(db())
    elif section == 'Servicios extra':
        catalog = load_catalog(db())
        if catalog is None:
            missing_migration()
        else:
            st.caption('Crea servicios y fija sus precios en el menú Servicios extra.')
            service_schedule(db(), catalog, key='blocks_svc')
    elif section == 'Personalizados':
        personal_schedule(db())
