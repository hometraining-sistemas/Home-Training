# Conectar Data Studio (Looker Studio) a Supabase

Data Studio lee solo las vistas del esquema `reporting`, mediante un usuario de **solo lectura** llamado `datastudio`. Esas vistas **no contienen nombres ni contactos** (los alumnos aparecen como un código anónimo).

## 1. Crear la contraseña del usuario (una sola vez, la hace el administrador del proyecto)
En Supabase → *SQL Editor* ejecutar (con una contraseña larga propia, **no** la publiques ni la pongas en el repositorio):
```sql
alter role datastudio with password 'ESCRIBE-AQUI-UNA-CONTRASEÑA-LARGA';
```

## 2. Datos de conexión
En Supabase pulsa **Connect** → *Session pooler*. Data Studio necesita IPv4, por eso se usa el pooler:
- Host: `aws-…-sa-east-1.pooler.supabase.com` (cópialo desde Connect)
- Puerto: `5432`
- Base de datos: `postgres`
- Usuario: `datastudio.fbfjvspkbmpvjfdegans` (el rol + punto + referencia del proyecto)
- Contraseña: la del paso 1
- Activar **SSL**.

## 3. En Data Studio
1. Crear → *Fuente de datos* → conector **PostgreSQL**.
2. Ingresar los datos anteriores.
3. Elegir una tabla del esquema `reporting` (`sesiones`, `asistencia`, `pagos`, `planes`, `alumnos_riesgo`) y *Conectar*. Repetir para cada una.
4. Crear el informe y agregar las visualizaciones de `docs/indicadores.md`.

## Recomendaciones
- Programar la actualización de datos cada hora o diaria; no hace falta tiempo real.
- Si la contraseña se filtra: `alter role datastudio with password 'otra-nueva';`.
