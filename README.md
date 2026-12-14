# Home Training · Panel de gestión

Sistema web de gestión para el gimnasio HOME TRAINING (Antofagasta). Proyecto Integrador Transversal 2026 (A+S).

**Stack:** Streamlit (aplicación) · Supabase (base de datos y login) · GitHub (repositorio) · Data Studio (dashboard).

## Estructura
- `app.py` — entrada, login y menú por rol.
- `views/` — una pantalla por archivo.
- `lib/` — acceso a Supabase (`auth.py`), utilidades y lector de la lista de WhatsApp (`whatsapp.py`).
- `supabase/migrations/` — esquema de la base de datos, en orden.
- `docs/` — modelo de datos, indicadores, conexión a Data Studio, manual y checklist de traspaso.
- `tests/` — pruebas del lector de WhatsApp (`python -m pytest`).

## Correr en tu PC
```
pip install -r requirements.txt
copy .streamlit\secrets.toml.example .streamlit\secrets.toml    (y completar la clave publishable)
streamlit run app.py
```

## Seguridad
- `.streamlit/secrets.toml` **nunca** se sube a GitHub.
- La app consulta los datos con la clave *publishable* de Supabase y la sesión de cada usuario. La clave `service_role` se usa solo en el servidor, para crear cuentas de profesores y cambiar sus contraseñas; se guarda en los secretos y nunca se sube a GitHub.
- Los permisos se aplican en la base de datos (RLS), no solo en la pantalla.
- Usar datos ficticios en pruebas, capturas y demostraciones.
