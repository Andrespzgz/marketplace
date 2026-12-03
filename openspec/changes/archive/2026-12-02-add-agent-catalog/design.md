# Design

## Context

La aplicación usa Flask, MySQL y Vue; la sesión y los roles se comprueban contra cuentas activas. La protección de escrituras web enumera explícitamente los endpoints. El simulador ofrece tres modelos y el cliente HTTP existente acepta direcciones arbitrarias, por lo que no debe reutilizarse para visitar endpoints enviados por desarrolladores. Véanse la propuesta y la especificación del catálogo.

## Goals / Non-Goals

**Goals:** Persistir publicaciones y decisiones coherentes, proteger la revisión contra cambios concurrentes y habilitar vistas distintas según el rol.

**Non-Goals:** Invocar URLs aportadas por desarrolladores, ofrecer ejecuciones a usuarios del catálogo, integrar OpenRouter real, cobrar, gestionar historial o programar ejecuciones. La prueba administrativa del modelo simulado sí está incluida.

## Decisions

1. **Una fila por agente con propietario, estado y versión.** Usar clave foránea a cuentas, precio entero en centavos, campos de texto acotados, modelo y URL. Estados `pendiente`, `rechazado` y `aprobado`; incrementar versión al modificar o decidir. Precio cero se admite. Se evita una tabla de versiones completas, innecesaria para el alcance; no se promete historial de decisiones.
2. **Transiciones atómicas.** La aprobación compara ID, estado pendiente, versión observada y prueba exitosa asociada a esa versión; el rechazo compara ID, estado y versión sin exigir prueba. Una actualización simultánea o decisión anterior produce conflicto. Las modificaciones efectivas y el cambio a pendiente se guardan en la misma transacción. Los reenvíos rechazados conservan ID y propietario.
3. **Modelo controlado.** Mantener la lista explícita de los tres identificadores simulados en el servidor y presentarla en el formulario; rechazar valores ajenos. Esto evita depender de la disponibilidad de `/models` para publicar y garantiza que no se use OpenRouter real. Cambios futuros en el simulador requieren actualizar esta lista.
4. **URL informativa.** Validar sintaxis HTTP/HTTPS y longitud, sin acceder a la dirección ni enviar credenciales. Mostrarla como texto no ejecutable en la revisión. No usar el cliente HTTP genérico, que adjunta la llave configurada a la dirección recibida.
5. **Autorización y respuestas diferenciadas.** Rutas de gestión restringidas al propietario desarrollador activo, revisión al administrador activo y catálogo filtrado en servidor por estado aprobado. Respuestas públicas usan una lista explícita de campos y excluyen URL de prueba y datos internos. Reutilizar las comprobaciones actuales y añadir todas las nuevas escrituras a la protección Origin/JSON existente; la interfaz no sustituye autorización del servidor.
6. **Prueba administrativa por versión.** El servidor envía el mensaje y el modelo de la versión pendiente al endpoint fijo `chat/completions` del simulador configurado, con tiempo de espera acotado, sin aceptar destino del navegador. Solo una respuesta HTTP exitosa con contenido válido registra éxito, mediante actualización condicional que comprueba estado y versión tras la llamada. No mantener una transacción abierta durante la red. La aprobación comprueba atómicamente el éxito de la misma versión; cualquier cambio o reenvío lo invalida. Ante errores no se concede éxito y se permite rechazar o mantener pendiente. Configurar y verificar que el destino sea exclusivamente el simulador, sin redirigir a OpenRouter real.
7. **Formularios y revisión.** Añadir navegación y vistas Vue para catálogo, agentes propios y pendientes administrativos, con mensaje de prueba, respuesta, errores claros y actualización tras conflicto. Escapar texto proporcionado por usuarios; no insertar HTML sin sanitizar.

## Risks / Trade-offs

- [Una revisión antigua podría aprobar cambios no vistos] → Control de versión en la decisión y actualización condicional atómica.
- [Una prueba termina después de cambiar el agente o falla el simulador] → Registrar el éxito solo si la versión sigue pendiente y vigente; sin éxito no se aprueba. Informar errores y permitir rechazo.
- [Una URL maliciosa podría facilitar solicitudes internas o filtración de llaves] → No invocarla; presentarla como texto y evitar credenciales en ella.
- [Los modelos del simulador cambian] → Mantener la lista y verificarla frente al simulador durante pruebas de integración.
- [Cambios en agentes aprobados provocan indisponibilidad temporal] → Ocultarlos inmediatamente; es la política acordada para garantizar revisión previa.

## Migration Plan

La entrega se instala desde cero con un volumen nuevo: MySQL ejecuta los scripts de inicialización en orden. Verificar el arranque y el esquema en esa base nueva. La actualización de instalaciones existentes y la migración de sus datos quedan fuera del alcance de esta entrega.
