# Tasks

## 1. Persistencia y validación

- [x] 1.1 Crear esquema de agentes con propietario, estado, versión, resultado de prueba asociado a versión y precio en centavos; verificar su creación en una base nueva.
- [x] 1.2 Implementar validación de campos, URLs y los tres modelos simulados; comprobar entradas válidas, precio cero, importes inválidos, modelos desconocidos y URLs inválidas.
- [x] 1.3 Documentar la inicialización del catálogo desde cero; comprobar que el procedimiento coincide con el script y la configuración de despliegue.

## 2. API y seguridad

- [x] 2.1 Implementar creación y consulta de agentes propios para desarrolladores activos; verificar roles, propiedad, estado inicial y ausencia de invocaciones al endpoint de prueba.
- [x] 2.2 Implementar corrección y reenvío de rechazados y modificación de aprobados con transiciones atómicas; verificar identidad conservada, ocultación y rechazo de modificaciones ajenas.
- [x] 2.3 Implementar consulta y decisión administrativa con control de versión y prueba exitosa obligatoria para aprobar; verificar rechazo sin prueba, aprobación bloqueada sin éxito y conflictos de concurrencia.
- [x] 2.4 Implementar consulta de catálogo filtrada en servidor y respuestas con campos permitidos; verificar que solo aparecen aprobados y no se revela el endpoint de prueba.
- [x] 2.5 Integrar nuevas escrituras con protección de origen y JSON; verificar solicitudes legítimas, origen no autorizado y ausencia de sesión.
- [x] 2.6 Implementar prueba exclusiva para administradores contra el simulador configurado con mensaje y modelo de la versión pendiente; verificar respuesta válida, errores, tiempo de espera, permisos y que nunca se invoque la URL aportada.
- [x] 2.7 Asociar éxito a la versión mediante actualización condicional tras la respuesta y controlar el destino exclusivo del simulador; verificar modificación durante la prueba, reenvío, ausencia de éxito obsoleto y rechazo de destinos reales.

## 3. Interfaz

- [x] 3.1 Crear formulario de publicación y gestión propia con selector de modelos y estados; verificar alta, rechazo, corrección y reenvío desde la interfaz.
- [x] 3.2 Crear revisión administrativa con mensaje de prueba, respuesta y errores, y catálogo con navegación adecuada y datos escapados; verificar que la aprobación requiera éxito vigente y que el endpoint se presente como texto.

## 4. Integración

- [x] 4.1 Ejecutar el flujo completo con cuentas de prueba y simulador: publicar, fallar prueba, rechazar, reenviar, probar, aprobar y editar; verificar nueva prueba obligatoria y visibilidad en cada transición.
- [x] 4.2 Comparar los tres modelos admitidos con `/models` del simulador y comprobar que la entrega funciona sin OpenRouter real ni solicitudes al endpoint aportado.
