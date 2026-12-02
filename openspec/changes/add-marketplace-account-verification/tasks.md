# Tasks

## 1. Decisiones y esquema

- [x] 1.1 Ratificar con el grupo los criterios del bot, la política de códigos inválidos o referidores inactivos y los reintentos de correo. Verificar que el diseño y los escenarios reflejen el acuerdo antes de implementar los grupos que dependen de él.
- [x] 1.2 Preparar `database/init/02-modulos.sql` con las tablas y restricciones para aprobación, credenciales, referidos, crédito y correo pendiente. Probar el arranque limpio y la aplicación aditiva en una copia con cuentas existentes. Documentar respaldo y reversión conservando el volumen.

## 2. Aprobación, credenciales y referidos

- [x] 2.1 Añadir la operación común de aprobación en Flask. Verificar con MySQL la transición condicionada, el registro del actor, el resultado «ya aprobada» y la reversión ante un fallo de persistencia.
- [x] 2.2 Emitir la credencial y registrar el correo pendiente dentro de la transacción de aprobación. Probar la unicidad por cuenta, la exclusión del secreto de respuestas y logs y la protección de la copia pendiente de envío.
- [x] 2.3 Integrar los códigos de referido con el registro y ofrecer el código en la interfaz de usuarios activos. Probar el vínculo persistido antes de la aprobación, el comportamiento acordado para códigos inválidos y el acceso al código de las cuentas activas preexistentes.
- [x] 2.4 Registrar el abono de referido en la transacción de aprobación. Comprobar que se abonan 500 centavos de USD una sola vez, que las cuentas sin referido no generan abono y que un fallo revierte la activación y sus efectos.
- [x] 2.5 Entregar el correo pendiente después del commit con el cliente de Mailpit y la política acordada de reintentos. Probar un fallo seguido de recuperación, la misma credencial en la entrega, el retiro de la copia secreta y la contención entre consumidores.

## 3. Canales manual y automático

- [x] 3.1 Registrar el blueprint administrativo y añadir `AprobacionesView.vue` al router. Completar y verificar previamente las tareas 2.2 y 4.2 de `add-marketplace-auth` antes de habilitar el panel. Probar listado, revisión y aprobación para un administrador activo y rechazo para sesiones ausentes o roles insuficientes.
- [x] 3.2 Añadir la acción en `rutas_internas.py` y conectar el ciclo de `worker/src/robot.cpp` con el intervalo de 60 segundos. Restringir el canal al servicio y escribir logs directamente. Probar la aprobación de un perfil elegible, que otro permanezca pendiente y que una solicitud interna sin autorización sea rechazada.

## 4. Datos de auditoría y verificación conjunta

- [x] 4.1 Extender `seed.py` con solicitudes sintéticas y un referidor. Ejecutar la semilla dos veces para comprobar que conserva las cinco cuentas de prueba, sus credenciales y los datos ya existentes. Documentar cómo probar los flujos en un entorno aislado.
- [x] 4.2 Ejecutar el escenario simultáneo desde el canal administrativo y el del robot sobre una cuenta referida. Comprobar una aprobación, una credencial, un abono y una notificación, además del ingreso posterior del titular y la entrega en Mailpit tras un reintento. Usar una base de prueba, sin reinicializar el volumen del proyecto.
