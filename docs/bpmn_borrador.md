# Procesos (borrador para validar con el administrador)

> Borrador elaborado a partir de lo conversado con el equipo. **Hay que validarlo con el administrador de HOME TRAINING** y luego redibujarlo en la herramienta BPMN que defina la docente (Bizagi, Camunda Modeler, bpmn.io u otra). Los carriles representan a los actores.

## Situación actual (AS-IS): inscripción, asistencia y renovación
```mermaid
flowchart TD
  subgraph Alumno
    A1([Inicio]) --> A2[Escribe su nombre en la lista de WhatsApp<br/>antes de las 19:00 del día anterior]
    R1[Contacta al administrador para renovar]
  end
  subgraph Administrador
    B1[Publica la lista en WhatsApp] --> B2[Revisa nombres y cupos de cada bloque]
    B2 --> B3{¿Hay cupo?}
    B3 -- No --> B4[Avisa al alumno]
    B3 -- Sí --> B5[Mantiene la lista del día]
    B6[Descuenta clases y revisa vencimientos<br/>de forma manual]
    B7[Registra el pago de forma manual]
  end
  subgraph Profesor
    C1[Toma asistencia en la clase<br/>sin registro central]
  end
  B1 --> A2
  A2 --> B2
  B5 --> C1 --> B6
  B6 --> R1 --> B7 --> F([Fin])
```
**Problemas detectados:** listas dispersas en WhatsApp, descuento de clases y vencimientos manuales, sin visibilidad de quién dejó de asistir, sin cuadre del pago a profesores, sin indicadores.

## Situación propuesta (TO-BE): con el sistema
```mermaid
flowchart TD
  subgraph Administrador
    P1([Inicio]) --> P2[Genera el mensaje del día siguiente<br/>en el sistema y lo envía al grupo]
    P4[Pega la lista de WhatsApp en el sistema]
    P6[Revisa la lista, resuelve nombres dudosos<br/>y confirma inscripciones]
    P10[Contacta a alumnos por vencer o en riesgo]
    P12[Registra el pago y asigna el plan]
  end
  subgraph Alumno
    A1[Escribe su nombre en la lista<br/>antes de las 19:00]
    A2[Renueva su plan]
  end
  subgraph Sistema
    S1[Reconoce nombres, alerta repetidos<br/>y no encontrados]
    S2[Descuenta una clase del plan vigente<br/>al reservar]
    S3[Registra asistencia a nombre del profesor]
    S4[Calcula indicadores y alertas<br/>vencimientos, riesgo, ocupación]
    S5[Dashboard en Data Studio]
  end
  subgraph Profesor
    T1[Pasa asistencia en el sistema<br/>agrega o crea alumnos si hace falta]
  end
  P2 --> A1 --> P4 --> S1 --> P6 --> S2
  S2 --> T1 --> S3 --> S4
  S4 --> P10 --> A2 --> P12 --> S4
  S4 --> S5 --> F([Fin])
```
**Mejoras esperadas:** lista central y trazable, descuento automático, alertas de vencimiento y de inasistencia, registro de quién tomó cada asistencia, exportación a Excel y dashboard para decidir.
