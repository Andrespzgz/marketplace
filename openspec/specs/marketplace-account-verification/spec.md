# marketplace-account-verification Specification

## Purpose

Completar la verificación de cuentas de Marketplace para activar solicitudes revisadas, entregar credenciales de API y reconocer los referidos aprobados.

## Requirements

### Requirement: Aprobación desde el panel administrativo

Marketplace MUST permitir que un administrador activo liste y revise solicitudes pendientes y las apruebe desde un panel. Solo una solicitud pendiente SHALL poder pasar a activa mediante esta operación.

#### Scenario: Revisión y aprobación manual

- **WHEN** un administrador activo consulta las solicitudes y aprueba una cuenta pendiente tras revisar su perfil
- **THEN** Marketplace registra la aprobación con su actor, deja activa la cuenta y permite que el titular ingrese con su contraseña vigente.

#### Scenario: Operador sin permiso

- **WHEN** una persona sin sesión válida o con un rol distinto de administrador solicita listar, revisar o aprobar cuentas desde el canal administrativo
- **THEN** Marketplace rechaza la solicitud sin exponer perfiles de solicitantes ni cambiar estados.

### Requirement: Aprobación automática cada minuto

Un robot C++ MUST revisar cada minuto las solicitudes pendientes que cumplan los criterios acordados de completitud. El robot SHALL actuar como aprobador autorizado y usar la misma operación de aprobación que el administrador.

#### Scenario: Ciclo con perfiles elegibles y no elegibles

- **WHEN** el robot ejecuta un ciclo y encuentra una solicitud con correo y rol público válidos y un nombre de al menos tres caracteres, y otra con un nombre más corto
- **THEN** la elegible se aprueba mediante la operación compartida y la otra permanece pendiente para revisión.

#### Scenario: Solicitud interna sin autorización

- **WHEN** se invoca el canal del robot sin la autorización de servicio requerida
- **THEN** Marketplace rechaza la solicitud sin cambiar la cuenta ni emitir una credencial.

### Requirement: Una sola aprobación por solicitud

La aprobación MUST registrar una única activación y sus efectos por solicitud. Los reintentos SHALL reconocer una aprobación existente sin emitir otra credencial, aplicar otro abono ni crear otro correo pendiente.

#### Scenario: Aprobación manual y automática simultáneas

- **WHEN** un administrador y el robot aprueban simultáneamente la misma solicitud pendiente asociada a un referido elegible
- **THEN** existe una sola aprobación con su actor, una credencial emitida, un abono de 5 USD al referidor y una sola notificación de bienvenida registrada.

#### Scenario: Reintento al perder la respuesta

- **WHEN** un aprobador reintenta tras una aprobación ya guardada cuya respuesta no recibió
- **THEN** obtiene un resultado que indica que la cuenta ya fue aprobada y conserva los efectos originales.

#### Scenario: Falla el registro de los efectos

- **WHEN** no se puede guardar uno de los efectos requeridos de una aprobación
- **THEN** la cuenta permanece pendiente y no queda una credencial, un abono ni un correo parcial asociado a ese intento.

### Requirement: Entrega de la credencial de API

Marketplace MUST emitir una credencial individual al activar una cuenta y enviarla al titular en el correo de bienvenida. La clave secreta SHALL mantenerse fuera de las respuestas administrativas, las consultas de cuentas y los logs.

#### Scenario: Correo de bienvenida tras aprobación

- **WHEN** una aprobación queda confirmada y el servicio de correo acepta el envío
- **THEN** se entrega a la dirección del titular un correo de bienvenida con la credencial emitida para esa cuenta.

#### Scenario: Fallo y reintento de correo

- **WHEN** una cuenta se activa y el intento de enviar su correo falla
- **THEN** la cuenta continúa activa, la notificación queda disponible para reintento y la entrega posterior reutiliza la credencial ya emitida.

#### Scenario: Se agotan los intentos automáticos de correo

- **WHEN** fallan el envío inicial y los tres reintentos automáticos con esperas de 1, 5 y 15 minutos tras cada fallo
- **THEN** la notificación queda agotada y un administrador activo puede solicitar otro envío de la misma credencial.

### Requirement: Crédito por referido aprobado

Marketplace MUST ofrecer un código de referido a los usuarios activos. Una cuenta nueva registrada con un código elegible SHALL quedar vinculada al referidor y generar un único abono de 5 USD para él al ser aprobada.

#### Scenario: Registro referido pendiente

- **WHEN** una persona se registra con el código elegible de un usuario activo
- **THEN** la solicitud queda vinculada al referidor desde el registro y su crédito permanece igual mientras la solicitud esté pendiente.

#### Scenario: Referido aprobado

- **WHEN** una solicitud con un referido elegible se aprueba
- **THEN** el referidor recibe exactamente 5 USD y el movimiento queda asociado a esa solicitud.

#### Scenario: Código inválido o referidor ya inactivo

- **WHEN** se registra un alta con un código inexistente o de un usuario que ya no está activo
- **THEN** la solicitud se rechaza sin crear la cuenta ni el vínculo.

#### Scenario: El referidor se desactiva después del registro

- **WHEN** se aprueba una solicitud que quedó vinculada a un referidor elegible al registrarse y ese referidor ahora está inactivo
- **THEN** se conserva el vínculo y se abonan 5 USD al referidor una sola vez.

#### Scenario: Aprobación sin referido

- **WHEN** se aprueba una solicitud que se registró sin código de referido
- **THEN** se activa la cuenta sin crear un abono de referido.
