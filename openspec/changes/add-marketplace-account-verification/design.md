# Design

## Context

`add-marketplace-auth` crea cuentas públicas pendientes, limita el inicio de sesión a las activas y resuelve el rol vigente en Flask. El worker actual consulta pendientes cada 60 segundos y Mailpit recibe el correo de confirmación del registro. La tabla base de cuentas ya contiene los estados necesarios. La tarea 2.2 del cambio de autenticación debe proteger las escrituras administrativas y la 4.2 debe verificar esa protección en la aplicación web antes de habilitar el panel.

## Goals / Non-Goals

**Objetivos**

- Compartir una operación de aprobación entre los canales manual y automático, y conservar las cuentas y sus credenciales web.
- Separar el estado confirmado de la aprobación de la entrega de correo, con reintentos seguros.

**Fuera del alcance**

- Añadir la autenticación por API key al módulo de ejecución de agentes o implementar transferencias de crédito.
- Cambiar el login web, emitir credenciales retroactivas de forma masiva o activar solicitudes durante el arranque o la migración. Las solicitudes pendientes preexistentes siguen disponibles para revisión.

## Decisions

Las siguientes son propuestas técnicas. El enunciado y la especificación del cambio definen el comportamiento exigido.

1. **Aprobación compartida.** Usar un servicio Flask llamado desde un blueprint administrativo y desde `rutas_internas.py`. Registrar el actor de la aprobación, sea el ID del administrador o la identidad del robot. Dentro de una transacción MySQL, aplicar la transición solo si la cuenta sigue pendiente. La transacción que obtiene esa transición registra la credencial, el movimiento de referido cuando proceda y una notificación de bienvenida. Restricciones únicas por cuenta o por solicitud protegen los efectos ante reintentos. Un segundo intento tras el commit recibe «ya aprobada». Ante un fallo de persistencia se revierte el conjunto.
2. **Credencial y entrega.** Emitir un secreto aleatorio de alta entropía. Guardar un identificador y un verificador de la clave. Para reintentar el correo con la misma credencial, conservar la copia necesaria cifrada en una bandeja de salida persistente y eliminar el secreto de esa bandeja tras confirmar la entrega al transporte. Enviar a través de `correo.py` después del commit. El consumidor toma temporalmente la notificación antes de enviarla para evitar procesamientos paralelos y recupera trabajos abandonados. La bandeja persistente conserva el envío pendiente si el proceso se detiene tras la activación.
3. **Referidos.** Asignar un código único a los usuarios activos, incluidas las cuentas que ya estaban activas, y guardar el vínculo con la solicitud al registrarla. Representar el abono como un movimiento de 500 centavos de USD con unicidad por cuenta referida. Esta unidad facilita sumar créditos exactos y deja una referencia para los módulos futuros. Las solicitudes preexistentes sin referido se gestionan como altas sin código.
4. **Integración con la plantilla.** Crear el blueprint en `backend/app/rutas_aprobacion.py` y registrarlo en `__init__.py`. La vista `frontend/src/views/AprobacionesView.vue` se incorpora en el router y el servidor aplica `rol_requerido("admin")`. El worker C++ evalúa los criterios acordados en su ciclo de 60 segundos y usa una ruta interna autenticada que revalida el estado y la elegibilidad antes de aprobar. Restringir el acceso a esa ruta al servicio y escribir sus logs directamente. Un segundo worker con frecuencia distinta pertenece al futuro despacho de agentes.

## Risks / Trade-offs

- **Aprobaciones simultáneas o respuestas perdidas** → Transición condicionada al estado, restricción única para cada efecto y un resultado estable para reintentos.
- **Correo aceptado por SMTP con confirmación perdida** → Puede llegar una copia adicional del mensaje. Mantener una sola notificación lógica y reenviar la misma clave sin repetir la activación ni el abono.
- **Exposición de secretos pendientes de entrega** → Cifrar la copia de la bandeja con una clave separada y retirar el secreto tras el envío. Limitar respuestas administrativas y logs a datos de operación.
- **Criterios automáticos demasiado amplios** → Los datos mínimos del registro ya son obligatorios. Acordar criterios que permitan distinguir los perfiles aptos para aprobación automática antes de habilitar el robot.
- **Aprobación interna expuesta o permisos de sesión insuficientes** → Restringir la ruta del robot al servicio y completar 2.2 y 4.2 de autenticación antes de habilitar el panel.

## Migration Plan

1. Preparar tablas aditivas en `database/init/02-modulos.sql`, después del esquema base. Probar el arranque limpio en una instancia independiente.
2. Aplicar la actualización de esquema de forma explícita sobre una copia de prueba preexistente y documentar el respaldo previo al despliegue. Conservar el volumen, las filas de cuentas y las contraseñas. Los scripts de inicialización no se vuelven a ejecutar por reiniciar Compose.
3. Extender `seed.py` de forma idempotente con solicitudes sintéticas y un referidor para auditoría. Para revertir el despliegue, deshabilitar el panel, el robot y el consumidor, conservando las tablas y los movimientos ya registrados.

## Decisiones ratificadas

- **Completitud del perfil.** Una solicitud pendiente es elegible si tiene correo y rol público válidos y un nombre de al menos tres caracteres. Se usan los campos actuales del registro.
- **Códigos de referido.** Un código inválido se rechaza. La elegibilidad del referidor se fija al registrar el vínculo y una desactivación posterior no elimina el abono previsto.
- **Reintentos de correo.** Después del intento inicial se reintenta como máximo tres veces, con esperas de 1, 5 y 15 minutos tras cada fallo. Si se agotan, un administrador activo puede solicitar otro envío con la misma credencial.
