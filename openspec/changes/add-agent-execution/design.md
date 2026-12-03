# Diseño: ejecución de agentes

## Context

La verificación emite credenciales cuyo verificador ya reside en `credenciales_api`. El catálogo guarda precios en centavos y aprueba una versión después de una prueba en el simulador. El crédito existente proviene de `abonos_referido`. Véanse la [propuesta](proposal.md) y la [especificación](specs/agent-execution/spec.md).

## Goals / Non-Goals

- Mantener durables la identidad de la invocación, su reserva y su resultado, con una frontera transaccional clara para el dinero.
- Conservar la prueba administrativa vigente y permitir una auditoría local reproducible.
- Posponer reemisión de API keys, programación, transferencias, cambios a la publicación de modelos y conciliación con la factura del proveedor.

## Decisions

### Contrato HTTP y autenticación

- `POST /api/agentes/{id}/ejecuciones` recibe un mensaje de texto acotado y exige `Authorization: Bearer <clave Marketplace>` e `Idempotency-Key`. `GET /api/ejecuciones` ofrece historial paginado y `GET /api/ejecuciones/{id}` permite recuperar el detalle propio. Ambas consultas usan la misma API key.
- Mantener el contrato existente para integraciones y separar las rutas de sesión del navegador. En las rutas web, obtener la identidad de la sesión, comprobar el rol vigente de desarrollador o empresa activa y aplicar los controles de origen y solicitud JSON del proyecto al POST. El navegador no recibe ni necesita la API key. Ambos accesos comparten el servicio de ejecución, el cálculo de saldo y la consulta de historial y detalle, con las mismas comprobaciones de titularidad y el mismo espacio de claves de idempotencia por cuenta.
- Resolver la credencial con el esquema de verificación existente y comprobar el estado actual de la cuenta antes de cualquier lectura privada o efecto. Devolver un error genérico ante clave inválida y una respuesta indistinguible de un recurso inexistente para un detalle ajeno. Las claves, cabeceras de autorización, prompts y errores completos del proveedor quedan fuera de registros y respuestas de error.
- Un éxito guardado se recupera con su resultado. Una ejecución en curso devuelve su identificador y estado pendiente. Un fallo terminal devuelve su estado y motivo público estable. Las solicitudes no admitidas por validación, falta de saldo o configuración no crean una invocación. Una clave nueva identifica un intento nuevo.

### Catálogo e historial web

- Desde **Ejecutar**, cargar el precio del agente aprobado y el saldo disponible del servidor antes de la confirmación. Conservar una misma clave de idempotencia durante los reintentos del mismo envío. El servidor vuelve a comprobar aprobación y saldo antes de llamar al proveedor. Mostrar el resultado guardado o el fallo y el cargo confirmado, con un enlace a **Mis ejecuciones**.
- **Mis ejecuciones** reutiliza el saldo y la paginación del historial propio, con orden por fecha de admisión descendente y desempate estable. Mostrar estado vacío y consultar el resultado completo solo al abrir un detalle propio. Tanto la lista como el detalle se filtran en el servidor por la cuenta de la sesión.

### Actividad de agentes propios

- **Actividad**, desde **Mis agentes**, acepta un intervalo de fechas de calendario UTC. Interpretar las fechas inicial y final como inclusivas en la interfaz y consultar desde las 00:00 UTC del primer día hasta antes de las 00:00 UTC del día siguiente al último.
- Antes de agregar, comprobar en el servidor que el solicitante es un desarrollador activo y dueño del agente. Agrupar las ejecuciones admitidas por día UTC de admisión y devolver solo fecha, total, exitosas y fallidas. Una ejecución pendiente cuenta en el total y aparece en su desglose cuando se resuelve. Cada fila persistida cuenta una sola vez y las solicitudes rechazadas antes de la admisión no tienen fila que contar. Usar una respuesta dedicada para agregados, sin datos individuales ni reutilizar la serialización del historial.

### Datos y concurrencia

- Registrar por ejecución la cuenta, el agente, una instantánea de su nombre, versión, precio y modelo, el modelo efectivo del proveedor, la fecha UTC, la clave de idempotencia, la huella de la solicitud normalizada, el estado, el vencimiento, el resultado acotado y el motivo público de fallo. Usar unicidad por cuenta y clave. La huella incluye el identificador del agente y el mensaje normalizado, y permite detectar conflictos sin almacenar el prompt en claro.
- Calcular el saldo disponible en centavos como abonos de referidos menos débitos confirmados y reservas vigentes. Una ejecución exitosa es la fuente durable de su débito, vinculado de manera única a la ejecución. La consulta de abonos por referidos sigue representando ese ingreso, mientras que el cálculo de saldo disponible se centraliza para que todas las ejecuciones usen el mismo criterio.
- En una transacción corta, serializar las admisiones por cuenta, resolver primero la idempotencia, fijar una versión aprobada y reservar el precio si hay saldo. Confirmar la reserva antes de iniciar la llamada HTTPS o local al proveedor. Solo el proceso que logró la admisión puede iniciar la llamada. Evitar bloqueos de base de datos durante la espera de red.
- Al recibir una respuesta válida y acotada, bloquear y comprobar la reserva con el reloj de la base. Si sigue pendiente y vigente, guardar el resultado y confirmar el débito en una transacción. Liberar la reserva al cerrar cualquier fallo. Una actualización condicional hace que la recuperación y la confirmación compitan por el mismo estado sin crear dos transiciones terminales.
- Establecer un tiempo máximo de llamada menor que la vigencia de la reserva. Recuperar las reservas vencidas en el arranque y en barridos periódicos, y resolver vencimientos pendientes al consultar o reintentar una ejecución. Estas operaciones son idempotentes y no reenvían solicitudes.

### Proveedor y auditoría

- Mantener el simulador local como valor predeterminado del ZIP. Compartir el contrato de chat y la validación de la respuesta, con destinos de servidor separados para la prueba administrativa y la ejecución real.
- Para OpenRouter, exigir configuración explícita del servidor con credencial propia y correspondencia del identificador declarado en el catálogo con un modelo real. La correspondencia permite conservar los identificadores actuales del catálogo sin cambiar sus reglas de publicación. Capturar el destino efectivo al admitir la solicitud y evitar sustituciones automáticas. El operador valida la correspondencia antes de habilitarla. La prueba administrativa vigente avala únicamente la versión con el simulador.
- Usar tiempos de espera explícitos y una única llamada por admisión, sin reintentos automáticos de red. El cliente de Marketplace aporta el mensaje. El servidor elige el modelo y el destino configurado sin utilizar el endpoint de prueba registrado por el desarrollador.

## Risks / Trade-offs

- **Costo externo sin cobro local.** Si OpenRouter atendió la solicitud y la respuesta no llegó o no pudo persistirse, Marketplace absorbe el costo externo. El historial conserva el fallo local con USD 0. No se promete procesamiento externo exactamente una vez ante fallos de red.
- **Reserva abandonada.** Un proceso puede caerse antes o después de enviar la llamada. El vencimiento acota la retención del saldo. El recuperador cierra esa ejecución y descarta cualquier respuesta tardía.
- **Resultado en reposo.** El resultado persistido permite reintentos y puede contener datos del usuario. Limitar tamaño y acceso, y mostrar un extracto en listados. Una salida que incumpla el contrato de respuesta se trata como inválida.

## Migration Plan

1. Añadir esquema de ejecuciones e índices de idempotencia, historial y vencimiento. Mantener los abonos de referidos existentes como fuente de crédito y evitar copiarlos.
2. Verificar tanto una base limpia desde el ZIP como una base existente actualizada mediante un cambio de esquema aditivo. Activar OpenRouter solo después de comprobar la configuración del servidor.
3. Si se retira la función, cerrar la entrada de nuevas invocaciones y resolver las reservas vigentes antes de desactivar el recuperador. Conservar los resultados y débitos para mantener la trazabilidad.
