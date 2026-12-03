## ADDED Requirements

### Requirement: Crear y administrar programaciones

Marketplace MUST permitir que desarrolladores y empresas activos programen ejecuciones de agentes aprobados con un mensaje de texto. Cada persona SHALL poder consultar y administrar solo sus propias programaciones.

#### Scenario: Crear una recurrencia
- **WHEN** una cuenta activa crea una programación recurrente válida con frecuencia horaria o diaria
- **THEN** el plan queda activo, conserva el mensaje y el agente, y su primera ejecución se programa un intervalo después en UTC.

#### Scenario: Crear un disparo por saldo
- **WHEN** una cuenta activa crea una programación condicional con umbral válido
- **THEN** el plan queda activo y se despacha una sola vez cuando el saldo disponible supera estrictamente el umbral y cubre el precio vigente del agente.

#### Scenario: Datos inválidos o agente indisponible
- **WHEN** la frecuencia, el umbral, el mensaje o el agente no son válidos o el agente no está aprobado
- **THEN** se rechaza la programación sin crearla.

#### Scenario: Aislamiento y gestión
- **WHEN** el titular lista, pausa, reanuda o cancela un plan propio
- **THEN** solo se cambia el plan solicitado y no se revelan programaciones ajenas.

#### Scenario: Reanudar una recurrencia pausada
- **WHEN** el titular reanuda una recurrencia pausada
- **THEN** la próxima ocurrencia se fija un intervalo desde la reanudación, en UTC.

### Requirement: Despachar ejecuciones programadas

El despachador C++ MUST consultar el backend interno cada segundo y crear ocurrencias de forma durable, única y recuperable. Toda ocurrencia SHALL usar la reserva, el proveedor, la idempotencia, el historial y el cobro existentes.

#### Scenario: Ejecución recurrente elegible
- **WHEN** vence una programación recurrente activa y la cuenta y el agente siguen activos y aprobados, y hay saldo suficiente
- **THEN** se admite una sola ejecución para esa ocurrencia, se agenda el siguiente intervalo y su resultado y cobro aparecen en el historial normal.

#### Scenario: Saldo insuficiente en una recurrencia
- **WHEN** vence una recurrencia y el saldo no cubre el precio actual
- **THEN** el plan se pausa con motivo visible, no se invoca al proveedor y no se cobra.

#### Scenario: Condición de saldo
- **WHEN** una programación condicional activa supera su umbral, pero no alcanza a cubrir el precio
- **THEN** permanece activa sin invocar al proveedor; cuando el saldo supera el umbral y cubre el precio, crea una ocurrencia y queda completada.

#### Scenario: Fallo del proveedor
- **WHEN** una ocurrencia admitida falla o vence
- **THEN** queda en el historial como fallida con costo USD 0 y no se repite esa misma ocurrencia.

#### Scenario: Reinicio o despachos simultáneos
- **WHEN** el worker o el backend se reinician, o dos solicitudes internas compiten por una ocurrencia
- **THEN** el outbox recupera la ocurrencia sin duplicar la llamada ni el cobro.

#### Scenario: Pausa o cancelación con ocurrencia pendiente
- **WHEN** el titular pausa o cancela un plan antes de reclamar una ocurrencia pendiente
- **THEN** esa ocurrencia no se despacha; una ejecución ya iniciada no se interrumpe.
