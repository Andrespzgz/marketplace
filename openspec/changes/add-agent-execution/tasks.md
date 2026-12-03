# Tareas

## 1. Persistencia y acceso

- [x] 1.1 Añadir el esquema aditivo de ejecuciones con instantánea, estado, reserva, resultado, débito e índices. Verificar en MySQL una inicialización limpia, una actualización con abonos existentes y la unicidad de la clave por cuenta.
- [x] 1.2 Autenticar con la API key emitida y validar el estado vigente de su titular. Verificar el rechazo de credenciales ausentes, inválidas y de cuentas inactivas, sin acceso a datos ni efectos.

## 2. Admisión y contabilidad

- [x] 2.1 Admitir solo agentes aprobados, validar la entrada y capturar versión y precio. Probar que un cambio del catálogo no altera una ejecución admitida y que un agente indisponible no genera reserva.
- [x] 2.2 Reservar saldo de forma atómica antes del envío y resolver duplicados por cuenta, clave y huella. Probar saldo insuficiente, solicitudes concurrentes con claves distintas, duplicados simultáneos y conflicto con datos distintos.
- [x] 2.3 Guardar el resultado válido y confirmar el débito en una sola transacción. Introducir fallos de persistencia en la prueba y comprobar que no queda resultado exitoso ni descuento parcial.
- [x] 2.4 Liberar reservas por fallo, tiempo de espera, respuesta inválida o vencimiento y recuperar reservas abandonadas. Probar reinicio, competencia entre confirmación y recuperación y descarte de respuestas tardías, con costo de USD 0 y sin reenvío.

## 3. Proveedor y API pública

- [x] 3.1 Integrar la invocación con el simulador por defecto y OpenRouter por configuración del servidor. Documentar ambos modos y verificar con respuestas controladas el modelo efectivo, la ausencia de reintentos y el rechazo de una correspondencia faltante.
- [x] 3.2 Exponer invocación, estado, resultado y consulta privada paginada. Documentar autenticación e idempotencia y probar que un reintento recupera el resultado o fallo registrado sin otra llamada y que una cuenta no accede a invocaciones ajenas.

## 4. Verificación integral

- [x] 4.1 Verificar desde un ZIP descomprimido y una base nueva el cobro de una ejecución simulada financiada con un referido. Se comprobó el abono único de USD 5,00 mediante el flujo real de registro y aprobación con cuentas ficticias.
  1. Registrar y aprobar la cuenta ficticia A mediante el flujo existente. Recuperar su API key en Mailpit y copiar su código de referido desde el panel.
  2. Registrar la cuenta ficticia B con el código de A. Comprobar que A sigue con USD 0,00 mientras B está pendiente.
  3. Aprobar B y repetir la operación de aprobación para comprobar que A recibe un único abono de USD 5,00.
  4. Con la API key de A, ejecutar un agente aprobado de USD 1,20. Comprobar que se guarda la respuesta válida y se confirma un único débito de USD 1,20, con saldo disponible de USD 3,80. Repetir la misma solicitud con la misma clave de idempotencia y comprobar que devuelve el resultado guardado sin otro cobro ni cambio en el saldo.
  5. Verificar el historial privado, un fallo con costo cero y el rechazo por saldo insuficiente.
- [x] 4.2 Verificar la configuración real con un proveedor de prueba controlado y comprobar que la revisión administrativa sigue funcionando con el simulador. Se comprobó con respuestas controladas sin efectuar llamadas a OpenRouter.

## 5. Ejecución e historial web

- [x] 5.1 Añadir acceso web por sesión para desarrolladores y empresas activos, con controles de origen y reutilización del servicio de ejecución, saldo, historial e idempotencia. Probar que el acceso web no requiere API key, que se rechazan sesiones o roles inválidos y que la integración por API key conserva su comportamiento.
- [x] 5.2 Añadir «Ejecutar» al catálogo de agentes aprobados. Verificar que muestra precio y saldo antes de confirmar, permite escribir un mensaje y presenta resultado o motivo del fallo, importe y «Ver historial». Probar «USD 0 cobrados» en un fallo y que el rechazo por saldo insuficiente no contacta al proveedor.
- [x] 5.3 Añadir «Mis ejecuciones» al menú de desarrolladores y empresas con saldo, paginación descendente, estado vacío y detalle propio. Probar con dos cuentas consumidoras que cada lista y cada detalle quedan limitados a su titular, y que el resultado guardado se recupera desde la vista.

## 6. Actividad agregada y verificación integral web

- [x] 6.1 Añadir la consulta de actividad y la vista «Actividad» en «Mis agentes», con intervalo UTC y solo fecha, total, exitosas y fallidas. Probar con dos desarrolladores el acceso exclusivo a sus agentes, los límites del día UTC y la ausencia de filas individuales, horas exactas, identificadores de consumidores, mensajes, resultados y claves en la API y la pantalla.
- [x] 6.2 Verificar en conjunto el flujo con dos cuentas consumidoras y dos desarrolladores. Repetir una invocación con la misma clave y comprobar que conserva un solo débito y un solo conteo diario. Verificar que un fallo admitido cuenta una vez con costo cero y que el rechazo previo a la admisión queda fuera del agregado.
