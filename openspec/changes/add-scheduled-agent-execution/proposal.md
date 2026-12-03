# Propuesta: ejecuciones programadas de agentes

## Why

Marketplace permite ejecutar agentes manualmente, pero el enunciado también requiere que los usuarios puedan programar ejecuciones recurrentes o condicionadas por saldo, y que un robot C++ las despache.

## What Changes

- Permitir a desarrolladores y empresas activos programar agentes aprobados con un mensaje.
- Admitir frecuencias de una hora o un día en UTC y una condición de saldo que se dispara una sola vez.
- Permitir consultar, pausar, reanudar y cancelar programaciones propias.
- Añadir un despachador C++ que consulte al backend cada segundo.
- Ejecutar cada instancia mediante la reserva, idempotencia, proveedor e historial existentes.

## Out of Scope

- Transferencias entre usuarios.
- Cron personalizado, zonas horarias configurables o condiciones arbitrarias.
- Interrumpir una ejecución que ya está en curso.

## Impact

- Backend Flask, un esquema aditivo MySQL, frontend Vue y un modo nuevo del worker C++.
- Las ejecuciones programadas usan el mismo saldo y registro que las ejecuciones manuales.
