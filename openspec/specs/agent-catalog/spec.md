# agent-catalog Specification

## Purpose

Permitir publicar y revisar agentes, mostrando en el catálogo únicamente los aprobados por un administrador.

## Requirements

### Requirement: Publicación de agentes

El sistema MUST permitir que un desarrollador activo registre un agente con nombre, descripción, precio por ejecución en USD, categoría, endpoint de prueba y modelo simulado. El agente SHALL iniciar pendiente y asociado a su propietario.

#### Scenario: Envío válido
- **WHEN** un desarrollador activo envía todos los campos válidos
- **THEN** se crea su agente pendiente y no aparece en el catálogo.

#### Scenario: Datos inválidos
- **WHEN** faltan campos, el precio es negativo o no representa centavos exactos, el endpoint no es una URL HTTP o HTTPS válida, o el modelo no es uno de los tres simulados
- **THEN** se rechaza la solicitud sin crear ni modificar el agente.

#### Scenario: Rol no autorizado
- **WHEN** una empresa, administrador o usuario sin sesión intenta publicar
- **THEN** se deniega la operación y no se crea el agente.

### Requirement: Selección de modelo simulado

El formulario SHALL ofrecer `simulado/eco-1`, `simulado/resumen-1` y `simulado/lento-1`; el servidor MUST verificar el modelo recibido. El endpoint de prueba SHALL registrarse sin ser invocado por esta capacidad.

#### Scenario: Modelo admitido
- **WHEN** el desarrollador selecciona uno de los tres modelos
- **THEN** el identificador queda asociado al agente para su futura ejecución.

#### Scenario: Endpoint registrado
- **WHEN** se registra un endpoint válido
- **THEN** el administrador puede consultarlo durante la revisión y la plataforma no le envía solicitudes.

### Requirement: Revisión administrativa

Solo un administrador activo SHALL aprobar o rechazar agentes pendientes. La aprobación MUST requerir una prueba exitosa de la versión vigente y la decisión MUST aplicarse a la versión que el administrador revisó.

#### Scenario: Aprobación
- **WHEN** un administrador aprueba la versión pendiente vigente que tiene una prueba exitosa
- **THEN** el agente queda aprobado y visible en el catálogo.

#### Scenario: Aprobación sin prueba exitosa
- **WHEN** un administrador intenta aprobar una versión pendiente sin prueba exitosa vigente
- **THEN** se rechaza la aprobación y el agente permanece pendiente y oculto.

#### Scenario: Rechazo
- **WHEN** un administrador rechaza la versión pendiente vigente
- **THEN** el agente queda rechazado y oculto del catálogo.

#### Scenario: Revisión desactualizada
- **WHEN** el agente fue modificado o revisado después de que el administrador abrió la versión
- **THEN** se rechaza la decisión desactualizada sin cambiar el estado y se exige consultar la versión vigente.

#### Scenario: Decisión no autorizada
- **WHEN** alguien sin rol administrador activo intenta aprobar o rechazar
- **THEN** se deniega la operación sin cambiar el agente.

### Requirement: Prueba administrativa del modelo

Un administrador activo SHALL poder enviar un mensaje de prueba al simulador configurado usando el modelo de la versión pendiente. El sistema MUST asociar el resultado exitoso a esa versión y mostrar la respuesta al administrador.

#### Scenario: Respuesta exitosa
- **WHEN** el simulador responde correctamente a la prueba de la versión pendiente vigente
- **THEN** se muestra su respuesta y se registra el éxito para esa versión; el agente permanece pendiente hasta la decisión administrativa.

#### Scenario: Fallo de prueba
- **WHEN** el simulador falla, agota el tiempo de espera o devuelve una respuesta inválida
- **THEN** no se habilita la aprobación y el administrador puede dejar el agente pendiente o rechazarlo.

#### Scenario: Cambio durante la prueba
- **WHEN** la versión o el estado cambia mientras la prueba está en curso
- **THEN** el resultado no habilita la aprobación de la versión vigente y se informa del conflicto.

#### Scenario: Nueva versión
- **WHEN** el propietario modifica un agente aprobado o corrige y reenvía uno rechazado
- **THEN** la prueba anterior no habilita la aprobación de la nueva versión y debe realizarse otra prueba exitosa.

#### Scenario: Prueba no autorizada
- **WHEN** alguien sin rol administrador activo solicita la prueba
- **THEN** se deniega la operación sin contactar al simulador.

#### Scenario: Alcance de la prueba
- **WHEN** se prueba el modelo declarado
- **THEN** solo se contacta al simulador configurado y la prueba no certifica la calidad funcional del agente ni invoca el endpoint del desarrollador.

### Requirement: Gestión de agentes propios

Un desarrollador activo SHALL consultar sus propios agentes y estados, corregir y reenviar los rechazados, y modificar sus agentes aprobados. Una modificación efectiva de un agente aprobado SHALL dejarlo pendiente y oculto hasta una nueva aprobación.

#### Scenario: Reenvío tras rechazo
- **WHEN** el propietario corrige y reenvía su agente rechazado
- **THEN** se conserva su identidad, pasa a pendiente y permanece oculto hasta la aprobación.

#### Scenario: Modificación de agente aprobado
- **WHEN** el propietario modifica cualquier dato de un agente aprobado
- **THEN** el agente pasa a pendiente y deja de aparecer en el catálogo hasta una nueva aprobación.

#### Scenario: Agente ajeno
- **WHEN** un desarrollador intenta consultar la gestión privada o modificar un agente de otro propietario
- **THEN** se deniega el acceso sin revelar datos privados ni modificar el agente.

### Requirement: Visibilidad del catálogo

El catálogo MUST devolver únicamente datos públicos de agentes aprobados. Las vistas de gestión propias y administrativas SHALL restringirse a sus respectivos roles.

#### Scenario: Consulta del catálogo
- **WHEN** se consulta el catálogo con agentes pendientes, rechazados y aprobados
- **THEN** solo aparecen los aprobados; no se expone el endpoint de prueba ni datos privados de revisión.

#### Scenario: Acceso a la revisión
- **WHEN** un administrador activo consulta las solicitudes pendientes
- **THEN** puede ver los datos y la versión necesaria para tomar una decisión.
