"""Administración de Auth exclusivamente en el servidor y con autorización actualizada."""
import re

import streamlit as st
from supabase import create_client, ClientOptions

from lib.auth import db, is_admin, current_profile


class AccountError(Exception):
    pass


def configured():
    return bool(st.secrets.get('SUPABASE_SERVICE_ROLE_KEY'))


def _authorized_client():
    if not is_admin():raise AccountError('Solo el administrador puede gestionar cuentas.')
    if not configured():raise AccountError('Falta configurar SUPABASE_SERVICE_ROLE_KEY en los secretos del servidor.')
    # Verificación contra Auth y perfil actual: no se confía en un rol guardado en sesión.
    try:
        user=db().auth.get_user().user
        if not user or user.id!=current_profile()['id']:raise AccountError('Vuelve a iniciar sesión como administrador.')
        client=create_client(st.secrets['SUPABASE_URL'],st.secrets['SUPABASE_SERVICE_ROLE_KEY'],
                             options=ClientOptions(auto_refresh_token=False,persist_session=False))
        profile=client.table('profiles').select('id,role,active').eq('id',user.id).maybe_single().execute().data
        if not profile or not profile['active'] or profile['role']!='admin':raise AccountError('Tu cuenta ya no tiene permisos de administrador.')
        return client,user.id
    except AccountError:raise
    except Exception:raise AccountError('No pudimos verificar tus permisos. Vuelve a iniciar sesión.') from None


def validate_password(password):
    if len(password)<8:raise AccountError('La contraseña debe tener al menos 8 caracteres.')


def _auth_error(exc):
    code=str(getattr(exc,'code','') or '')
    status=str(getattr(exc,'status','') or getattr(exc,'status_code',''))
    if status in ('401','403') or code in ('not_admin','bad_jwt','invalid_credentials','unexpected_audience'):
        return 'Supabase rechazó el acceso a las cuentas. Revisa SUPABASE_SERVICE_ROLE_KEY: debe ser una clave privada de servidor del mismo proyecto, no la clave pública de la app.'
    if code in ('email_exists','user_already_exists','email_address_not_authorized'):return 'Ya existe una cuenta con ese correo, o el correo no está autorizado. Revisa la cuenta existente.'
    if code in ('email_address_invalid','validation_failed'):return 'Supabase rechazó los datos. Revisa el correo de acceso.'
    if code=='weak_password':return 'La contraseña no cumple la política de Supabase. Usa una más larga y variada.'
    safe=code if len(code)<=60 and (code.isalnum() or re.fullmatch(r'[a-z_]{1,60}',code)) else ''
    return 'No pudimos confirmar la operación de acceso. Revisa la cuenta antes de reintentar.'+(f' Código: {safe}.' if safe else '')


def change_email(user_id,email):
    email=email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise AccountError('Escribe un correo válido.')
    client,_=_authorized_client()
    profile=client.table('profiles').select('id,role').eq('id',user_id).maybe_single().execute().data
    if not profile or profile['role']!='teacher':raise AccountError('Desde este panel solo puedes cambiar el correo de profesores.')
    try:
        user=client.auth.admin.update_user_by_id(user_id,dict(email=email,email_confirm=True)).user
        if not user or (user.email or '').lower()!=email:raise AccountError('No pudimos confirmar el correo nuevo. Revisa la ficha antes de reintentar.')
    except AccountError:raise
    except Exception as exc:raise AccountError(_auth_error(exc)) from None


def create_teacher(name,email,password):
    name=name.strip();email=email.strip().lower()
    if len(name)<2:raise AccountError('Escribe el nombre del profesor.')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise AccountError('Escribe un correo válido.')
    validate_password(password)
    client,_=_authorized_client()
    try:
        user=client.auth.admin.create_user(dict(email=email,password=password,email_confirm=True,user_metadata=dict(full_name=name))).user
    except Exception as exc:raise AccountError(_auth_error(exc)) from None
    if not user:raise AccountError('No pudimos confirmar la creación. Actualiza las cuentas antes de reintentar.')
    try:
        client.table('profiles').update(dict(full_name=name,role='teacher',active=True)).eq('id',user.id).execute()
    except Exception:
        # Solo se elimina la cuenta recién creada en esta operación; nunca una cuenta previa.
        try:client.auth.admin.delete_user(user.id)
        except Exception:raise AccountError('La cuenta se creó, pero no pudimos activarla. Actualiza la lista y revisa su estado antes de reintentar.') from None
        raise AccountError('No se pudo activar la cuenta y se revirtió su creación. Inténtalo nuevamente.') from None
    return user.id


def change_password(user_id,password):
    """Cambia la contraseña de un profesor o administrador y devuelve su correo de acceso."""
    validate_password(password)
    client,_=_authorized_client()
    profile=client.table('profiles').select('id,role').eq('id',user_id).maybe_single().execute().data
    if not profile or profile['role'] not in ('teacher','admin'):raise AccountError('No encontramos esa cuenta del equipo. Actualiza la lista antes de reintentar.')
    try:user=client.auth.admin.update_user_by_id(user_id,dict(password=password)).user
    except Exception as exc:raise AccountError(_auth_error(exc)) from None
    return (user.email if user else '') or ''


def account_emails():
    client,_=_authorized_client();result={};page=1
    try:
        while True:
            response=client.auth.admin.list_users(page=page,per_page=100)
            users=response if isinstance(response,(list,tuple)) else response.get('users') if isinstance(response,dict) else getattr(response,'users',None)
            if not isinstance(users,(list,tuple)):raise AccountError('Supabase devolvió un formato de cuentas no compatible. Revisa la versión de supabase instalada.')
            for user in users:
                uid=user.get('id') if isinstance(user,dict) else user.id
                email=user.get('email') if isinstance(user,dict) else user.email
                result[uid]=email or ''
            if len(users)<100:return result
            page+=1
    except AccountError:raise
    except Exception as exc:raise AccountError('No se pudieron cargar los correos. '+_auth_error(exc)) from None


def account_details(user_id):
    """Devuelve solo campos de la ficha; nunca tokens, contraseñas ni metadatos privados."""
    client,_=_authorized_client()
    try:
        user=client.auth.admin.get_user_by_id(user_id).user
        if not user:raise AccountError('No se encontró la cuenta de acceso.')
        return {field:getattr(user,field,None) for field in (
            'email','phone','created_at','last_sign_in_at','email_confirmed_at')}
    except AccountError:raise
    except Exception as exc:raise AccountError('No pudimos cargar los datos de acceso. '+_auth_error(exc)) from None
