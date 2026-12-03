# Propuesta: ejecución de agentes

## Why

Marketplace ya permite invocar agentes aprobados por API key y consultar sus cobros. Los desarrolladores y las empresas necesitan ese flujo en el catálogo web, y los desarrolladores necesitan conocer el uso de sus agentes sin acceder a los datos individuales de quienes los ejecutan.

## What Changes

- Incorporar una API de invocación autenticada con la credencial de Marketplace y restringida a agentes aprobados.
- Reservar el precio publicado antes de contactar al proveedor. Guardar la respuesta válida y confirmar el débito en una sola transacción, con recuperación de reservas y reintentos idempotentes.
- Ofrecer historial privado de invocaciones admitidas con agente, fecha, costo y resultado resumido, incluidos los fallos con costo de USD 0.
- Permitir que desarrolladores y empresas activos ejecuten agentes aprobados y consulten su saldo, historial y resultados propios desde la sesión del navegador. Mantener la API key para integraciones.
- Mostrar en **Mis agentes** la actividad de cada agente propio mediante conteos diarios de ejecuciones admitidas, exitosas y fallidas en UTC.
- Usar el simulador por defecto en una instalación desde el ZIP y permitir el uso de OpenRouter desde la configuración del servidor.

## Capabilities

### New Capabilities

- `agent-execution` comprende ejecución por API key y desde el navegador, control del saldo, recuperación, historial privado y actividad agregada de agentes propios.

### Modified Capabilities

## Impact

- Backend Flask, cliente de inferencia y persistencia MySQL de ejecuciones y débitos. Se reutilizan las credenciales emitidas, el precio del catálogo en centavos y los abonos de referidos.
- La ampliación afecta el catálogo web, la navegación, **Mis ejecuciones** y **Actividad** en **Mis agentes**. La actividad se obtiene de las ejecuciones admitidas ya registradas, sin requerir un cambio de esquema.
- La revisión administrativa del catálogo conserva su prueba con el simulador. La ejecución programada y las transferencias quedan para sus propios módulos.
