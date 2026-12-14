"""Planes: el administrador agrega, edita, desactiva o elimina los planes que se ofrecen."""
from html import escape

import streamlit as st

from lib.auth import db, is_admin
from lib.payments import normalized
from lib.plan_admin import CATEGORIAS, HORARIOS, alumnos_por_plan, cargar_planes, guardar, resumen, validar
from lib.ui import page_header
from lib.utils import clp

if not is_admin():
    st.error("Esta sección está disponible para el administrador.")
    st.stop()

sb = db()

st.markdown("""
<style>
[class*="st-key-plan_card_"] { background: var(--card); border: 1px solid var(--line); border-radius: 14px; padding: 14px 20px; }
[class*="st-key-plan_card_"] [data-testid="stMarkdownContainer"] { margin-bottom: 0 !important; }
.ht-plan .a { font-size: 16px; font-weight: 700; color: var(--text); display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.ht-plan .p { font-size: 15px; font-weight: 700; color: var(--lime-text); }
.ht-plan .b { font-size: 13px; color: var(--muted); margin-top: 4px; }
.ht-plan .n { font-size: 12px; color: var(--muted); margin-top: 2px; font-style: italic; }
.ht-plan-tag { font-size: 11px; font-weight: 600; padding: 2px 8px; border-radius: 99px; background: var(--track); color: var(--muted); }
.ht-plan-tag.on { background: var(--green-bg); color: var(--green); }
.ht-plan-tag.off { background: var(--amber-bg); color: var(--amber); }
</style>
""", unsafe_allow_html=True)


def bloques():
    try:
        return sorted({b['name'] for b in sb.table('blocks').select('name').eq('active', True).execute().data})
    except Exception:
        return []


def formulario(plan, planes, clave):
    """Campos del plan. Devuelve los datos ingresados."""
    plan = plan or {}
    nombre = st.text_input('Nombre del plan', value=plan.get('name', ''), max_chars=80, key=clave + '_name',
                           placeholder='Ej.: 12 Sesiones 3 meses')
    a, b = st.columns(2)
    categoria = a.selectbox('Tipo', list(CATEGORIAS), index=list(CATEGORIAS).index(plan.get('category', 'open_box')),
                            format_func=CATEGORIAS.get, key=clave + '_cat')
    precio = b.number_input('Precio (CLP)', min_value=0, step=1000, value=int(plan.get('price') or 0), key=clave + '_price')
    c, d = st.columns(2)
    dias = c.number_input('Vigencia (días)', min_value=1, step=1, value=int(plan.get('validity_days') or 30), key=clave + '_days')
    meses = d.number_input('Duración (meses)', min_value=1, step=1, value=int(plan.get('months') or 1), key=clave + '_months')
    e, f = st.columns(2)
    ilimitado = e.toggle('Clases OpenBox ilimitadas', value=bool(plan) and plan.get('open_box_classes') is None, key=clave + '_unl')
    clases = f.number_input('Clases OpenBox', min_value=0, step=1, value=int(plan.get('open_box_classes') or (0 if categoria == 'personal' else 12)),
                            key=clave + '_ob', disabled=ilimitado)
    g, h = st.columns(2)
    personales = g.number_input('Clases personalizadas', min_value=0, step=1, value=int(plan.get('personal_classes') or 0), key=clave + '_pc')
    recovery = h.number_input('Sesiones de Recovery', min_value=0, step=1, value=int(plan.get('recovery_sessions') or 0), key=clave + '_rec')
    datos = dict(name=nombre, category=categoria, price=precio, validity_days=dias, months=meses, unlimited=ilimitado,
                 open_box_classes=clases, personal_classes=personales, recovery_sessions=recovery)
    with st.expander('Condiciones opcionales', expanded=bool(plan.get('max_age') or plan.get('weekly_limit') or plan.get('allowed_blocks'))):
        i, j = st.columns(2)
        datos['max_age'] = i.number_input('Edad máxima (0 = sin límite)', min_value=0, max_value=99, step=1, value=int(plan.get('max_age') or 0), key=clave + '_age')
        datos['weekly_limit'] = j.number_input('Clases por semana (0 = sin límite)', min_value=0, max_value=14, step=1,
                                               value=int(plan.get('weekly_limit') or 0), key=clave + '_week')
        opciones = sorted(set(bloques()) | set(plan.get('allowed_blocks') or []))
        datos['allowed_blocks'] = st.multiselect('Bloques permitidos (vacío = todos)', opciones, default=plan.get('allowed_blocks') or [], key=clave + '_blocks')
        if categoria == 'personal':
            k, l = st.columns(2)
            datos['group_size'] = k.selectbox('Personas por clase', [1, 2], index=1 if plan.get('group_size') == 2 else 0,
                                              format_func=lambda n: 'Individual' if n == 1 else 'Pareja', key=clave + '_group')
            datos['time_slot'] = l.selectbox('Horario', list(HORARIOS), index=list(HORARIOS).index(plan.get('time_slot')),
                                             format_func=HORARIOS.get, key=clave + '_slot')
    datos['notes'] = st.text_area('Notas (opcional)', value=plan.get('notes') or '', max_chars=500, height=80, key=clave + '_notes')
    datos['active'] = st.toggle('Disponible para asignar a alumnos', value=plan.get('active', True), key=clave + '_active')
    return datos


def guardar_y_salir(datos, planes, plan_id, mensaje):
    registro, error = validar(datos, planes, plan_id)
    if error:
        st.error(error)
        return
    try:
        guardar(sb, registro, plan_id)
    except Exception:
        st.error('No se pudo guardar el plan. Revisa la conexión y vuelve a intentarlo.')
        return
    st.session_state['_planes_flash'] = mensaje
    st.rerun()


@st.dialog('Nuevo plan', width='medium')
def dlg_nuevo(planes):
    datos = formulario(None, planes, 'plan_new')
    if st.button('Crear plan', type='primary', width='stretch', key='plan_new_ok'):
        guardar_y_salir(datos, planes, None, 'Plan creado. Ya aparece al asignar un plan a un alumno.')


@st.dialog('Editar plan', width='medium')
def dlg_editar(plan, planes, usos):
    if usos:
        st.caption(f'{usos} plan(es) de alumnos se crearon con este plan. Los cambios se aplican solo a los planes que asignes desde ahora; '
                   'los alumnos que ya lo tienen conservan sus condiciones.')
    datos = formulario(plan, planes, f"plan_{plan['id']}")
    if st.button('Guardar cambios', type='primary', width='stretch', key=f"plan_{plan['id']}_ok"):
        guardar_y_salir(datos, planes, plan['id'], 'Plan actualizado.')


@st.dialog('Eliminar plan', width='small')
def dlg_eliminar(plan):
    st.write(f"¿Eliminar **{plan['name']}**?")
    st.caption('Nadie tiene este plan asignado, así que se puede eliminar. Esta acción no se puede deshacer.')
    a, b = st.columns(2)
    if a.button('Volver', width='stretch', key='plan_del_back'):
        st.rerun()
    if b.button('Eliminar', type='primary', width='stretch', key='plan_del_ok'):
        try:
            sb.table('plans').delete().eq('id', plan['id']).execute()
        except Exception:
            st.error('No se pudo eliminar. Si el plan ya se usó, desactívalo en su lugar.')
            return
        st.session_state['_planes_flash'] = 'Plan eliminado.'
        st.rerun()


def cambiar_estado(plan):
    activo = not plan.get('active')
    sb.table('plans').update({'active': activo}).eq('id', plan['id']).execute()
    st.session_state['_planes_flash'] = ('Plan activado: vuelve a ofrecerse al asignar planes.' if activo
                                         else 'Plan desactivado: ya no se ofrece al asignar planes.')


head, action = st.columns([4, 1.4], vertical_alignment='center')
with head:
    page_header('Planes', 'Agrega, edita o desactiva los planes que se ofrecen al asignar un plan a un alumno')
planes = cargar_planes(sb)
usos = alumnos_por_plan(sb)
if action.button('Nuevo plan', type='primary', icon=':material/add:', width='stretch', key='plan_new'):
    dlg_nuevo(planes)
if '_planes_flash' in st.session_state:
    st.success(st.session_state.pop('_planes_flash'))

f1, f2, f3 = st.columns([2.2, 1.6, 1.6], vertical_alignment='bottom')
buscar = f1.text_input('Buscar plan', placeholder='Nombre o nota', icon=':material/search:', key='plan_search')
tipo = f2.segmented_control('Tipo', ['Todos'] + list(CATEGORIAS.values()), default='Todos', key='plan_type') or 'Todos'
estado = f3.segmented_control('Estado', ['Activos', 'Inactivos', 'Todos'], default='Activos', key='plan_state') or 'Activos'

visibles = [p for p in planes
            if (tipo == 'Todos' or CATEGORIAS.get(p.get('category')) == tipo)
            and (estado == 'Todos' or bool(p.get('active')) == (estado == 'Activos'))
            and all(w in normalized(p['name'] + ' ' + (p.get('notes') or '')) for w in normalized(buscar).split())]
activos = sum(1 for p in planes if p.get('active'))
st.caption(f'{len(visibles)} plan(es) en la lista · {activos} activos de {len(planes)}. '
           'Solo los planes activos aparecen al asignar o renovar un plan. Editar un plan no cambia los planes que ya tienen los alumnos.')
if not visibles:
    st.info('No hay planes con esos filtros.')
for plan in visibles:
    n = usos.get(plan['id'], 0)
    etiqueta = '<span class="ht-plan-tag on">Activo</span>' if plan.get('active') else '<span class="ht-plan-tag off">Inactivo</span>'
    with st.container(key=f"plan_card_{plan['id']}"):
        info, botones = st.columns([3.2, 2], vertical_alignment='center')
        notas = f'<div class="n">{escape(plan["notes"])}</div>' if plan.get('notes') else ''
        info.markdown(
            f'<div class="ht-plan"><div class="a">{escape(plan["name"])}{etiqueta}'
            f'<span class="ht-plan-tag">{CATEGORIAS.get(plan.get("category"), "OpenBox")}</span></div>'
            f'<div class="p">{clp(plan.get("price"))}</div><div class="b">{escape(resumen(plan))}'
            f'{" · " + str(n) + " asignado(s)" if n else ""}</div>{notas}</div>', unsafe_allow_html=True)
        e, d, x = botones.columns(3)
        if e.button('Editar', key=f"plan_edit_{plan['id']}", icon=':material/edit:', width='stretch'):
            dlg_editar(plan, planes, n)
        d.button('Desactivar' if plan.get('active') else 'Activar', key=f"plan_toggle_{plan['id']}", width='stretch',
                 on_click=cambiar_estado, args=(plan,))
        if x.button('Eliminar', key=f"plan_del_{plan['id']}", width='stretch', disabled=bool(n),
                    help='Ya hay alumnos con este plan: desactívalo para que no se siga ofreciendo.' if n else 'Eliminar este plan'):
            dlg_eliminar(plan)
