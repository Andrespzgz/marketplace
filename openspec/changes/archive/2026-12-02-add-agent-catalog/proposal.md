# Proposal

## Why

Marketplace todavía no dispone de un catálogo de agentes ni de una revisión administrativa de sus publicaciones. Se necesita que los desarrolladores activos presenten agentes y que solo el contenido aprobado sea visible.

## What Changes

- Permitir que desarrolladores activos registren y gestionen sus agentes con nombre, descripción, precio por ejecución en USD, categoría, endpoint de prueba y modelo simulado.
- Incorporar revisión administrativa con aprobación y rechazo, y mostrar en el catálogo únicamente agentes aprobados.
- Exigir una respuesta exitosa del simulador para la versión revisada antes de aprobarla; el administrador conserva la decisión de aprobar o rechazar.
- Permitir corregir y reenviar el mismo agente rechazado; cualquier modificación de uno aprobado lo oculta y lo devuelve a revisión.
- Ofrecer los tres modelos del simulador y validar la selección en el servidor. Registrar el endpoint de prueba para revisión sin invocarlo.
- Quedan fuera invocar el endpoint aportado, ofrecer ejecuciones a usuarios del catálogo, integrar OpenRouter real, cobrar, gestionar historial y programar ejecuciones.

## Capabilities

### New Capabilities

- `agent-catalog`: publicación, revisión, administración propia y visibilidad de agentes.

### Modified Capabilities

Ninguna.

## Impact

Se amplían la API Flask, el esquema MySQL y la interfaz Vue, reutilizando autenticación, autorización y protección de escrituras existentes. La prueba administrativa usa exclusivamente el simulador configurado; la ejecución para usuarios pertenece a un cambio posterior.
