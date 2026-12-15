"""Cuentas del equipo: creación y contraseñas mediante Auth de servidor."""
import streamlit as st

from lib.auth import db, current_profile, is_admin, login, logout
from lib.ui import page_header
from lib.payments import all_rows, normalized
from lib.staff_accounts import configured, account_emails, create_teacher, change_password, change_email, account_details, AccountError

if not is_admin():
    st.error('Esta sección está disponible solo para administradores.');st.stop()


@st.dialog('Crear cuenta de profesor',width='medium')
def create_dialog():
    st.caption('La cuenta quedará activa y podrá entrar con su correo y contraseña. Tendrá acceso a la asistencia de todas las modalidades.')
    with st.form('create_teacher',clear_on_submit=False):
        name=st.text_input('Nombre completo',max_chars=120)
        email=st.text_input('Correo de acceso',max_chars=254)
        password=st.text_input('Contraseña inicial',type='password')
        confirmation=st.text_input('Repetir contraseña',type='password')
        if st.form_submit_button('Crear cuenta activa',type='primary',width='stretch'):
            if password!=confirmation:st.error('Las contraseñas no coinciden.');return
            try:create_teacher(name,email,password)
            except AccountError as exc:st.error(str(exc));return
            st.session_state['accounts_flash']='Cuenta creada y activa. Entrega al profesor su correo y contraseña por un medio privado.'
            st.rerun()


@st.dialog('Cambiar contraseña',width='medium')
def password_dialog(profile):
    st.write(f"**{profile['full_name']}**")
    st.caption('La nueva contraseña reemplazará la anterior. No se muestra ni se conserva la contraseña actual.')
    own=profile['id']==current_profile()['id']
    if own:st.info('Es tu propia cuenta: desde ahora entrarás con la nueva contraseña.')
    with st.form('teacher_password'):
        password=st.text_input('Nueva contraseña',type='password')
        confirmation=st.text_input('Repetir nueva contraseña',type='password')
        if st.form_submit_button('Guardar nueva contraseña',type='primary',width='stretch'):
            if password!=confirmation:st.error('Las contraseñas no coinciden.');return
            try:email=change_password(profile['id'],password)
            except AccountError as exc:st.error(str(exc));return
            if own:
                # Supabase puede cerrar las sesiones de la cuenta al cambiar su contraseña: se entra de nuevo con la nueva.
                try:error=login(email,password)
                except Exception:error='No se pudo renovar la sesión.'
                if error:logout()
            st.session_state['accounts_flash']='Tu contraseña fue actualizada.' if own else 'Contraseña actualizada. Entrégala a la persona por un medio privado.'
            st.rerun()


@st.dialog('Editar cuenta',width='medium')
def edit_dialog(profile):
    original_email=None
    if profile['role']=='teacher' and configured():
        try:original_email=account_details(profile['id']).get('email') or ''
        except AccountError as exc:st.warning(str(exc))
    with st.form('staff_profile_'+profile['id']):
        name=st.text_input('Nombre completo',value=profile['full_name'],max_chars=120)
        email=None
        if profile['role']=='teacher':
            email=st.text_input('Correo de acceso',value=original_email or '',max_chars=254,disabled=original_email is None)
            st.caption('Este es el correo con el que inicia sesión. Para asignar una contraseña, usa el botón Contraseña de su cuenta.')
        role=st.selectbox('Rol',['teacher','admin'],index=0 if profile['role']=='teacher' else 1,format_func=lambda r:'Profesor' if r=='teacher' else 'Administrador')
        active=st.toggle('Acceso activo',value=profile['active'])
        if st.form_submit_button('Guardar cambios',type='primary',width='stretch'):
            if len(name.strip())<2:st.error('Escribe el nombre.');return
            if profile['id']==current_profile()['id'] and (role!='admin' or not active):st.error('No puedes quitarte el acceso de administrador.');return
            email_changed=False
            if email is not None and original_email is not None and email.strip().lower()!=original_email.lower():
                try:change_email(profile['id'],email);email_changed=True
                except AccountError as exc:st.error(str(exc));return
            try:db().table('profiles').update(dict(full_name=name.strip(),role=role,active=active)).eq('id',profile['id']).execute()
            except Exception:
                st.error('El correo se actualizó, pero no se guardaron los cambios de nombre, rol y acceso. Revisa la ficha antes de reintentar.' if email_changed else 'No pudimos guardar la cuenta. Actualiza antes de reintentar.');return
            st.session_state['accounts_flash']='Cuenta actualizada.';st.rerun()


@st.dialog('Ficha del integrante',width='medium')
def profile_dialog(profile,email,ready):
    from lib.payments import local_time
    st.subheader(profile['full_name'])
    st.caption(('Administrador' if profile['role']=='admin' else 'Profesor')+' · '+('Acceso activo' if profile['active'] else 'Acceso desactivado'))
    details={}
    if ready:
        try:details=account_details(profile['id'])
        except AccountError as exc:st.error(str(exc))
    with st.container(border=True):
        st.write('**Correo de acceso**')
        st.write(details.get('email') or email or 'No disponible. Revisa la configuración de acceso a cuentas.')
        if details.get('phone'):
            st.write('**Teléfono de la cuenta**')
            st.write(details['phone'])
    def date_text(value,empty):
        stamp=local_time(value)
        return stamp.strftime('%d/%m/%Y · %H:%M') if stamp else empty
    a,b=st.columns(2)
    a.write('**Cuenta creada**')
    a.write(date_text(details.get('created_at') or profile.get('created_at'),'Sin fecha disponible'))
    b.write('**Último inicio de sesión**')
    b.write(date_text(details.get('last_sign_in_at'),'Aún no ha ingresado' if details else 'No disponible'))
    st.write('**Estado del correo**')
    st.write('Confirmado' if details.get('email_confirmed_at') else 'Sin confirmar' if details else 'No disponible')
    st.info('Puede gestionar el gimnasio y las cuentas del equipo.' if profile['role']=='admin' else 'Puede pasar asistencia en todas las modalidades y clases, y añadir personas sin reserva. Las correcciones de registros guardados las realiza el administrador.')


@st.fragment
def account_name(profile,email,ready):
    if st.button(profile['full_name'],key='account_profile_'+profile['id'],type='tertiary',help='Ver correo y ficha de la cuenta'):
        profile_dialog(profile,email,ready)


@st.fragment
def account_actions(profile,ready):
    a,b=st.columns(2)
    if a.button('Editar acceso',key='edit_account_'+profile['id'],width='stretch'):edit_dialog(profile)
    if b.button('Contraseña',key='password_'+profile['id'],width='stretch',disabled=not ready):password_dialog(profile)


st.markdown('<style>[class*="st-key-staff_account_card_"]{background:#fff;border:1px solid #dce3d4!important;border-radius:14px;padding:16px;}[class*="st-key-account_profile_"] button{padding:0!important;text-align:left!important;}[class*="st-key-account_profile_"] button p{font-size:17px!important;font-weight:700!important;color:#365316!important;text-decoration:underline;text-underline-offset:3px;}</style>',unsafe_allow_html=True)
page_header('Profesores y cuentas','Crea los accesos del equipo y administra sus permisos')
if 'accounts_flash' in st.session_state:st.success(st.session_state.pop('accounts_flash'))
ready=configured()
a,b=st.columns([3,1.5])
a.caption('Todos los profesores activos pueden pasar asistencia y añadir personas sin reserva en cualquier clase.')
if b.button('Crear profesor',icon=':material/person_add:',type='primary',width='stretch',disabled=not ready):create_dialog()
if not ready:
    st.info('Para crear cuentas y cambiar correos o contraseñas desde aquí, falta configurar SUPABASE_SERVICE_ROLE_KEY en los secretos del servidor. Puedes seguir editando el acceso de las cuentas existentes.')
profiles=all_rows(lambda a,b:db().table('profiles').select('id,full_name,role,active,created_at').order('full_name').order('id').range(a,b))
with st.expander('Asistencia de profesores: confirmar clases y jornadas',expanded=False):
    if st.toggle('Mostrar asistencia del equipo',key='load_staff_report'):
        from lib.teacher_presence import presence_panel
        presence_panel(db(),profiles)
emails={}
if ready:
    try:emails=account_emails()
    except AccountError as exc:st.error(str(exc))
query=st.text_input('Buscar integrante',placeholder='Nombre o correo',icon=':material/search:')
status=st.pills('Mostrar',['Todos','Activos','Inactivos'],default='Todos') or 'Todos'
visible=[p for p in profiles if normalized(query) in normalized(p['full_name']+' '+emails.get(p['id'],'')) and (status=='Todos' or p['active']==(status=='Activos'))]
st.caption(f'{len(visible)} cuenta(s)')
for profile in visible:
    with st.container(border=True,key="staff_account_card_"+profile["id"]):
        info,actions=st.columns([3,2],vertical_alignment='center')
        with info:
            account_name(profile,emails.get(profile['id'],''),ready)
        info.caption(('Administrador' if profile['role']=='admin' else 'Profesor')+' · '+('🟢 Activo' if profile['active'] else '⚪ Sin acceso'))
        if emails.get(profile['id']):info.caption(emails[profile['id']])
        with actions:account_actions(profile,ready)
