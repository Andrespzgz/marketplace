# Guía: ejecuciones programadas de agentes

## Requisitos

- Inicia sesión con una cuenta activa de rol `desarrollador` o `empresa`.
- El agente debe estar aprobado y visible en el catálogo.
- Para ejecutar un agente de pago, el saldo debe cubrir su precio vigente. Consulta la [guía de créditos referidos](../../GUIA_CREDITOS_REFERIDOS.md).
- El servicio `dispatcher` debe estar activo. En Compose consulta su estado con `docker compose ps`.

## Crear y probar una ejecución condicional

Esta modalidad permite probar el despacho sin esperar una hora:

1. Levanta el proyecto con `docker compose up --build -d`.
2. Ingresa a Marketplace y abre **Programaciones**.
3. Selecciona un agente aprobado y **Cuando haya saldo**.
4. Escribe `0.00` como umbral para una prueba inmediata. El saldo disponible debe ser estrictamente mayor a USD 0 y cubrir el precio actual del agente.
5. Escribe el mensaje que recibirá el agente y selecciona **Crear programación**.
6. Espera unos segundos. La programación debe quedar **Completada**; en **Última ejecución** debe aparecer el resultado.
7. Abre **Mis ejecuciones** y verifica el resultado, el estado y el importe cobrado. Si el proveedor falla, aparece como fallida y el cobro es USD 0.
8. Revisa `docker compose logs dispatcher` si necesitas diagnosticar un despacho fallido.

La condición se evalúa cada segundo. Alcanzar el umbral no basta si el saldo no cubre el precio vigente: el plan continúa activo hasta que ambas condiciones se cumplan. Cuando se despacha, el plan condicional se completa y no vuelve a ejecutarse.

## Probar una recurrencia

1. En **Programaciones**, crea un plan **Recurrente**, elige **Cada hora** o **Cada día** y escribe el mensaje.
2. La primera ejecución se programa un intervalo después de crear el plan. Todas las fechas se calculan en UTC.
3. Para verificar el despacho sin esperar el intervalo, copia el identificador que aparece junto al agente y ejecuta esta actualización puntual en una base local de pruebas:

   ```sql
   UPDATE programaciones_agentes
   SET proxima_ejecucion = UTC_TIMESTAMP(6)
   WHERE id = <ID_DE_LA_PROGRAMACION>
     AND estado = 'activa'
     AND tipo = 'recurrente';
   ```

4. Espera unos segundos y verifica la ejecución en **Mis ejecuciones**. El siguiente vencimiento queda programado a una hora o un día desde el despacho.
5. Pulsa **Pausar** y comprueba que no se creen ejecuciones futuras. Pulsa **Reanudar**: la siguiente fecha se calcula desde ese momento. **Cancelar** es terminal y no se puede deshacer.

La actualización SQL solo se recomienda en datos de prueba; no adelantes vencimientos en una base de producción.

## Probar saldo insuficiente

Usa una cuenta activa sin crédito y un agente con precio mayor que cero. Crea una recurrencia y adelanta su fecha como en el paso anterior. Al vencer, el plan debe quedar **Pausado** con el motivo de saldo insuficiente. No se invoca al agente ni se cobra. Después de agregar crédito, pulsa **Reanudar** para programar un nuevo vencimiento.

## Cómo funciona el despacho

- El servicio C++ `dispatcher` llama al endpoint interno autenticado cada segundo. Es independiente del `worker` de aprobaciones y correos.
- El backend crea un registro durable por ocurrencia y reclama una sola a la vez. Tras un reinicio, los leases vencidos se pueden recuperar sin repetir el cobro.
- Cada invocación usa las mismas reservas, clave de idempotencia, proveedor e historial que una ejecución manual.
- Un fallo del proveedor se registra en **Mis ejecuciones** con costo USD 0. Un fallo de admisión pausa el plan con un motivo visible.
- Pausar o cancelar detiene ocurrencias aún no reclamadas. Una ejecución que el despachador ya reclamó no se interrumpe.
- El precio vigente del agente se usa en cada ejecución recurrente.

## Instalar en una base de datos existente

Los scripts de `database/init/` se ejecutan automáticamente solo al crear un volumen MySQL nuevo. Para conservar datos existentes:

1. Haz y verifica un respaldo lógico de MySQL.
2. Copia el script aditivo al contenedor y aplícalo a la base configurada en `MYSQL_DATABASE`:

   ```bash
   docker compose cp database/init/05-programaciones-agentes.sql db:/tmp/05-programaciones-agentes.sql
   docker compose exec db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root "$MYSQL_DATABASE" < /tmp/05-programaciones-agentes.sql'
   ```

3. Comprueba la tabla `programaciones_agentes` y reconstruye los servicios:

   ```bash
   docker compose exec db sh -c 'MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -u root "$MYSQL_DATABASE" -e "SHOW TABLES;"'
   docker compose up --build -d backend dispatcher web
   ```

El script `05-programaciones-agentes.sql` es aditivo y no borra cuentas, saldos ni ejecuciones. No uses `docker compose down -v` para una actualización: ese comando elimina el volumen y todos sus datos.
