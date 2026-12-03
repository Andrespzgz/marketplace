# Diseño: ejecuciones programadas de agentes

## Decisiones

- Los usuarios activos con rol `desarrollador` o `empresa` pueden programar cualquier agente aprobado.
- La recurrencia permite `hora` o `dia`, en UTC. La primera ocurrencia queda para un intervalo después de crear o reanudar el plan. Si el despachador estuvo apagado, no se acumulan ocurrencias omitidas: la siguiente fecha se calcula desde el despacho actual.
- El plan condicional se completa al crear una única ocurrencia cuando el saldo disponible es estrictamente mayor al umbral y también cubre el precio vigente.
- Si una recurrencia vence con saldo insuficiente, se pausa sin invocar al proveedor ni cobrar. El usuario puede fondear su cuenta y reanudarla.
- Cada ocurrencia se registra durablemente antes de invocar al proveedor. Su clave de idempotencia deriva de la programación y la ocurrencia, y la ejecución pasa por el servicio contable existente.
- El despachador C++ usa un modo distinto del worker de aprobaciones. Consulta un endpoint interno autenticado cada segundo, sin ejecutar aprobaciones o correos en cada ciclo.
- Pausar o cancelar detiene ocurrencias aún no reclamadas; no interrumpe una ejecución ya iniciada. Cancelar es terminal.
- Las reservas, débitos e historial de una ocurrencia son los de `ejecuciones_agentes`; los fallos no confirmados cuestan USD 0.

## Persistencia

- `programaciones_agentes` conserva propietario, agente, mensaje, tipo, frecuencia o umbral, estado y próxima fecha UTC.
- `despachos_programados` funciona como outbox de ocurrencias. La unicidad por programación y fecha, más un lease recuperable, evita despachos duplicados y permite retomar trabajos tras un reinicio.
- El esquema es aditivo. En una base existente se debe aplicar `05-programaciones-agentes.sql` después de respaldarla; en una base nueva se aplica automáticamente al inicializar el volumen.
