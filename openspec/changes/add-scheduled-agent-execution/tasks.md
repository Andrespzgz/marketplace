# Tareas

## 1. Esquema y ejecución compartida

- [x] 1.1 Crear tablas aditivas para programaciones y outbox, con restricciones e índices de vencimiento.
- [x] 1.2 Reutilizar el flujo existente de admisión, proveedor, idempotencia, reserva y cobro para invocaciones web y programadas.

## 2. Gestión y despachador

- [x] 2.1 Implementar creación, lista privada, pausa, reanudación y cancelación de planes.
- [x] 2.2 Implementar materialización y reclamación transaccional de ocurrencias, vencimientos y recuperación.
- [x] 2.3 Añadir el endpoint interno autenticado y modo C++ de despacho cada segundo en un servicio Compose separado.

## 3. Interfaz y documentación

- [x] 3.1 Crear la vista de programaciones para crear y gestionar los planes propios.
- [x] 3.2 Documentar reglas, operación, prueba manual y aplicación del esquema a una base existente.

## 4. Verificación

- [x] 4.1 Probar frecuencias, umbral estricto, cuenta/agente no disponible, saldo insuficiente, pausa, cancelación e idempotencia en MySQL aislado.
- [x] 4.2 Construir frontend y worker; verificar en Compose el despacho de una ejecución con el simulador y su historial/cobro.
