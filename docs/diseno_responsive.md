# Diseño responsive

Las pantallas deben funcionar en PC, iPad y celular. Los ajustes compartidos están en `lib/responsive.py` y se cargan desde `lib/ui.py`. El flujo de WhatsApp añade sus estilos en `lib/registration_style.py`.

- Las tarjetas distribuyen sus columnas según el espacio disponible, incluido el espacio que ocupa el menú lateral.
- Los formularios reducen columnas en tablet y teléfono. Los campos y acciones deben seguir siendo accesibles al tacto.
- En pantallas táctiles se usan campos de al menos 16 px y botones de al menos 44 px para facilitar la interacción y evitar el zoom automático al escribir en iOS.
- Las tablas de alumnos, asistencia y pagos conservan sus columnas y permiten desplazamiento horizontal dentro del recuadro. La página completa no debe desplazarse horizontalmente.
- La confirmación de inscripciones se mantiene visible y respeta el menú lateral y el área inferior segura del dispositivo.
- El menú utiliza el comportamiento de apertura y cierre de Streamlit. Los estilos reconocen tanto `data-collapsed` como `aria-expanded`.

## Comprobación antes de entregar cambios visuales

Revisar como mínimo 320×740 y 390×844 (teléfonos), 768×1024 y 820×1180 (tablet vertical), 1024×768 (tablet horizontal), y 1366×900 y 1440×1000 (PC). Probar el menú abierto y cerrado, formularios, filtros, scroll de tablas, mensajes de error y acciones inferiores.

La revisión automatizada se realiza con Chromium y datos ficticios. La simulación de tamaños permite detectar problemas de distribución; la compatibilidad específica de Safari debe comprobarse en Safari o en un dispositivo Apple cuando esté disponible.
