# Proposal

## Why

Marketplace ya registra cuentas pendientes, pero el grupo aún necesita completar la activación y sus efectos para cumplir el módulo de registro y verificación. El panel y el robot deben poder aprobar la misma solicitud sin duplicar credenciales, créditos ni notificaciones.

## What Changes

- **Requisitos del enunciado.** Un administrador revisa y aprueba solicitudes desde un panel. Un robot C++ simula esa función cada minuto para perfiles que cumplen los criterios básicos de completitud.
- **Requisitos del enunciado.** La activación genera una credencial de API y el usuario recibe un correo de bienvenida con ella. Los usuarios activos obtienen un código de referido. Un alta que usa el código produce un abono único de 5 USD para el referidor al ser aprobada.
- **Alcance acordado.** El panel y el robot usan la misma operación de aprobación. El cambio cubre aprobaciones simultáneas, reintentos y fallos de correo. El consumo de la API key para ejecutar agentes y las transferencias quedan para sus módulos.
- **Decisiones ratificadas.** El bot usa los campos ya registrados y exige un nombre de al menos tres caracteres. Se rechazan códigos inválidos, la elegibilidad del referido se fija al registrar el vínculo y el correo admite tres reintentos automáticos más el reenvío solicitado por un administrador activo.

## Capabilities

### New Capabilities

- `marketplace-account-verification` — aprobación manual y automática, entrega de la credencial de API y crédito por referido.

### Modified Capabilities

## Impact

- **Dependencia con `add-marketplace-auth`.** Reutiliza el alta pendiente, las sesiones y los controles de rol y estado. El robot simula la función de aprobación del administrador con identidad de servicio. Antes de habilitar el panel se requiere la protección de escrituras de la tarea 2.2 y su verificación web de la 4.2. La planificación de este cambio puede avanzar mientras ambas están pendientes.
- La implementación futura afectará al registro Flask, las rutas de aprobación, la vista administrativa Vue, el worker C++, el envío a Mailpit, las tablas nuevas de MySQL y los datos semilla. Las cuentas y el volumen existentes deben conservarse.
