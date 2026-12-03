# Spec Delta

## Purpose

Permitir ejecutar agentes aprobados con API key o sesión web, pagar con el crédito disponible y consultar resultados y cobros propios. Permitir que los desarrolladores consulten los conteos diarios de sus agentes.

## ADDED Requirements

### Requirement: Acceso mediante API key

Marketplace MUST autenticar la API de ejecución e historial con la credencial de Marketplace emitida al titular y comprobar que la cuenta sigue activa. La identidad SHALL derivarse de la credencial.

#### Scenario: Credencial inválida o cuenta no activa
- **WHEN** falta la API key, es inválida o su titular ya no está activo
- **THEN** Marketplace rechaza el acceso sin revelar datos, contactar al proveedor ni modificar el saldo.

### Requirement: Ejecución de una versión aprobada

Marketplace MUST aceptar nuevas invocaciones únicamente para agentes aprobados con una entrada válida. Cada invocación admitida SHALL conservar la versión, el modelo y el precio vigentes al admitirla.

#### Scenario: Agente indisponible o entrada inválida
- **WHEN** el agente no existe, no está aprobado o la entrada es inválida
- **THEN** Marketplace rechaza la solicitud sin contactar al proveedor ni reservar saldo.

#### Scenario: Cambio durante la ejecución
- **WHEN** el precio o la versión del agente cambia después de admitir una invocación
- **THEN** esa invocación conserva los datos fijados al admitirla y las nuevas invocaciones se evalúan con el estado vigente.

### Requirement: Reserva de saldo

Marketplace MUST reservar el precio de una invocación de forma atómica antes de contactar al proveedor. El saldo disponible SHALL descontar las reservas vigentes y los débitos confirmados.

#### Scenario: Saldo insuficiente
- **WHEN** el importe excede el saldo disponible
- **THEN** Marketplace rechaza la solicitud antes de llamar al proveedor y no crea una reserva ni un débito.

#### Scenario: Solicitudes simultáneas
- **WHEN** dos invocaciones de una cuenta compiten por saldo suficiente para una sola
- **THEN** solo una se admite y el saldo disponible nunca queda por debajo de cero.

### Requirement: Confirmación atómica del cobro

Marketplace MUST guardar la respuesta válida del proveedor y confirmar el débito del precio reservado en la misma transacción, mientras la reserva siga vigente. Solo después de confirmar SHALL devolver un resultado exitoso.

#### Scenario: Éxito persistido
- **WHEN** llega una respuesta válida antes del vencimiento y se confirma la transacción
- **THEN** quedan guardados el resultado y un único débito por el precio reservado, visible como costo en el historial.

#### Scenario: Cobro financiado con un referido
- **GIVEN** la cuenta A tiene USD 0,00 mientras la cuenta B, registrada con su código de referido, está pendiente
- **WHEN** B se aprueba y se vuelve a intentar la misma aprobación
- **THEN** A recibe un único abono de USD 5,00 y, aun tras el reintento de aprobación, tiene USD 5,00 de saldo disponible.
- **WHEN** A ejecuta con su API key un agente aprobado de USD 1,20 y Marketplace guarda una respuesta válida y confirma el débito en la misma transacción
- **THEN** se registra un solo cobro de USD 1,20 y el saldo disponible de A queda en USD 3,80.
- **WHEN** A repite la misma solicitud con la misma clave de idempotencia
- **THEN** Marketplace devuelve el resultado guardado sin volver a llamar al proveedor ni generar otro cobro, y el saldo disponible sigue en USD 3,80.

#### Scenario: Falla al guardar el resultado o el débito
- **WHEN** la transacción que guarda la respuesta y confirma el débito falla
- **THEN** no queda un resultado exitoso ni un débito parcial, y Marketplace no informa éxito.

### Requirement: Cierre de ejecuciones fallidas

Marketplace MUST cerrar con costo de USD 0 las invocaciones admitidas que fallen, agoten el tiempo de espera, reciban una respuesta inválida o queden con una reserva vencida. El cierre SHALL liberar la reserva e impedir la confirmación posterior del cobro.

#### Scenario: Error, tiempo de espera o respuesta inválida
- **WHEN** el proveedor falla, vence el tiempo de espera o la respuesta no es válida
- **THEN** Marketplace libera la reserva y registra la ejecución fallida con costo de USD 0, aunque el proveedor haya procesado la solicitud.

#### Scenario: Reinicio y reserva vencida
- **WHEN** una reserva pendiente vence durante o después de un reinicio
- **THEN** Marketplace la recupera y registra el fallo con costo de USD 0, sin volver a invocar al proveedor.

#### Scenario: Respuesta tardía
- **WHEN** llega una respuesta después de vencer la reserva o de cerrar la ejecución
- **THEN** Marketplace descarta la respuesta y no crea un débito.

### Requirement: Reintentos idempotentes

Marketplace MUST exigir una clave de idempotencia para invocar y asociarla a la cuenta y a la solicitud. Un reintento de una invocación ya admitida SHALL recuperar su estado o su resultado guardado sin repetir la llamada ni el cobro.

#### Scenario: Solicitud simultánea con la misma clave
- **WHEN** la misma cuenta envía simultáneamente la misma invocación con la misma clave
- **THEN** existe una sola reserva y se inicia como máximo una llamada al proveedor.

#### Scenario: Recuperación de una ejecución terminal
- **WHEN** la cuenta reintenta una invocación exitosa o fallida con la misma clave y los mismos datos
- **THEN** recibe el resultado guardado o el fallo registrado, sin una nueva invocación ni un nuevo débito.

#### Scenario: Clave reutilizada con datos distintos
- **WHEN** la cuenta envía otro agente o modifica la entrada con una clave ya asociada a una invocación
- **THEN** Marketplace devuelve un conflicto y conserva intacta la invocación original.

### Requirement: Historial privado de invocaciones

Marketplace MUST permitir a cada titular autenticado consultar sus invocaciones admitidas con agente, fecha, estado, costo confirmado y resultado resumido. La consulta SHALL limitarse a la cuenta autenticada.

#### Scenario: Consulta del historial propio
- **WHEN** una cuenta consulta su historial tras una invocación exitosa y otra fallida
- **THEN** ve ambas, con el débito de la exitosa y costo de USD 0 para la fallida, sin exponer claves ni el prompt completo.

#### Scenario: Intento de consultar invocaciones ajenas
- **WHEN** otra cuenta intenta consultar una ejecución que no le pertenece
- **THEN** Marketplace no revela sus datos ni su existencia.

### Requirement: Ejecución desde el catálogo web

Marketplace MUST permitir que desarrolladores y empresas activos con sesión ejecuten agentes aprobados desde el catálogo. La vista SHALL mostrar el precio y el saldo disponible antes de confirmar el mensaje y reutilizar las reglas de reserva, cobro e idempotencia de la API.

#### Scenario: Confirmación y resultado desde el catálogo
- **WHEN** un desarrollador o una empresa activos seleccionan «Ejecutar» en un agente aprobado
- **THEN** ven el precio y su saldo disponible y pueden escribir un mensaje y confirmar sin introducir una API key.
- **WHEN** la ejecución termina
- **THEN** la interfaz muestra el resultado guardado o el motivo del fallo, el importe cobrado y «Ver historial». Si falla, muestra «USD 0 cobrados».

#### Scenario: Saldo insuficiente al confirmar
- **WHEN** el servidor recibe una confirmación web y el saldo disponible no cubre el precio
- **THEN** Marketplace informa el motivo y rechaza la solicitud antes de contactar al proveedor o cobrar.

#### Scenario: Sesión o rol fuera de alcance
- **WHEN** alguien intenta ejecutar desde el navegador sin una sesión de desarrollador o empresa activa
- **THEN** el servidor rechaza la solicitud sin invocar al proveedor ni afectar el saldo.

### Requirement: Mis ejecuciones en el navegador

Marketplace MUST ofrecer «Mis ejecuciones» a desarrolladores y empresas activos. La vista SHALL mostrar saldo e invocaciones propias paginadas, de la más reciente a la más antigua, con agente, fecha y hora, estado, importe cobrado y resumen cuando exista. El servidor MUST comprobar la titularidad en la lista y en el detalle.

#### Scenario: Consulta y recuperación del resultado propio
- **WHEN** el titular abre «Mis ejecuciones» y selecciona una ejecución propia con resultado guardado
- **THEN** ve su saldo, su historial ordenado y puede recuperar el resultado en el detalle. Si aún no tiene invocaciones, la vista muestra un estado vacío.

#### Scenario: Dos consumidores con historiales independientes
- **WHEN** dos cuentas activas han ejecutado agentes y una intenta consultar el detalle de la otra o incluir sus ejecuciones en la lista
- **THEN** cada lista contiene solo las ejecuciones del titular autenticado y los detalles ajenos no revelan datos ni su existencia.

### Requirement: Actividad agregada del agente propio

Marketplace MUST permitir a un desarrollador activo consultar en «Mis agentes» la actividad de un agente de su propiedad para un intervalo de fechas. La API y la vista SHALL mostrar únicamente fecha UTC y conteos diarios de ejecuciones admitidas, exitosas y fallidas. El servidor MUST comprobar la propiedad del agente.

#### Scenario: Conteo UTC sin duplicación
- **WHEN** un desarrollador consulta un intervalo que contiene ejecuciones admitidas, reintentos con la misma clave y solicitudes rechazadas antes de la admisión
- **THEN** cada ejecución se cuenta una vez en su día UTC de admisión, las rechazadas quedan fuera y los reintentos no generan otro cobro ni incrementan el total. Las ejecuciones pendientes cuentan en el total y se desglosan cuando se resuelven.

#### Scenario: Aislamiento entre desarrolladores
- **WHEN** dos desarrolladores consultan la actividad de sus agentes e intentan consultar la de un agente ajeno
- **THEN** cada uno accede solo a los conteos de sus agentes. La API y la pantalla omiten filas individuales, horas exactas, identificadores de consumidores, mensajes, resultados y claves.

### Requirement: Proveedor de inferencia configurable

Marketplace SHALL usar el simulador por defecto en una instalación desde el ZIP. OpenRouter MUST habilitarse desde el servidor, con su propia credencial y una correspondencia explícita para el modelo declarado. El solicitante no podrá elegir el destino ni el modelo del proveedor.

#### Scenario: Instalación nueva para auditoría
- **WHEN** se ejecuta un agente aprobado con la configuración predeterminada del ZIP
- **THEN** Marketplace usa el simulador y permite completar el flujo sin una clave de OpenRouter.

#### Scenario: Enrutamiento real configurado
- **WHEN** el servidor habilita OpenRouter y configura la correspondencia para el modelo declarado por el agente aprobado
- **THEN** Marketplace invoca ese modelo de OpenRouter con su credencial de servidor.

#### Scenario: Modelo sin correspondencia en modo real
- **WHEN** la configuración real no asigna un modelo al identificador declarado
- **THEN** Marketplace rechaza la invocación antes de llamar al proveedor y no elige otro modelo de forma implícita.
