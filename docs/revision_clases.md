# Revisión de clases y planes

La sección Alumnos conserva los saldos registrados en los planes. OpenBox consume una sesión al inscribirse; marcar asistencia no descuenta de nuevo. Una cancelación dentro del plazo devuelve la clase. Las personalizadas consumen al marcar presente, según los triggers existentes.

El listado ahora permite filtrar «Clases por regularizar», «Plan excedido» y «Sin plan». La ficha muestra cada reserva o asistencia OpenBox sin respaldo de plan o fuera de la vigencia de su plan asociado. Se conserva la asociación histórica; no se atribuye una clase vieja al plan nuevo solo porque ahora exista saldo. Las renovaciones futuras no reemplazan al plan vigente en la vista.

Las asistencias por regularizar y las reservas sin respaldo pueden representar la misma clase; no deben sumarse como dos deudas. Las reservas futuras sin plan se distinguen de las asistencias confirmadas. Un contador mayor que el total comprado se muestra como exceso, sin ocultarlo al limitar el saldo restante a cero. Los planes ilimitados no generan exceso artificial.

Estas alertas son de revisión, no crean cobros, no modifican los contadores y no cargan clases al plan siguiente. No prueban por qué quedó sin plan una inscripción: puede corresponder a falta de saldo, falta de vigencia o una asociación histórica ausente. La revisión de cobertura detallada es de OpenBox; en personalizadas solo se revisa el exceso del contador. Falta acordar con el gimnasio cómo convertir los casos por regularizar en deudas, si se consumen las faltas y cómo se pagan las clases del equipo antes de automatizar esas reglas.
