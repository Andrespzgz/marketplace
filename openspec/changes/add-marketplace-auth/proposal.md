# Proposal

## Why

La plantilla de Marketplace ya ofrece registro y sesiones, pero los permisos de la API y el almacenamiento de contraseñas no protegen adecuadamente las cuentas. Esta primera iteración establece una base de identidad para los módulos posteriores y conserva el acceso de las cuentas de prueba.

## What Changes

- **Requisito del enunciado.** El registro público solicita nombre, correo, contraseña y tipo de cuenta. Solo admite desarrolladores y empresas. Las cuentas nuevas quedan pendientes hasta que las apruebe un administrador o el robot que simula esa función.
- **Alcance acordado.** Asegurar el inicio y cierre de sesión, aplicar los permisos en el servidor y limitar el acceso al perfil propio.
- **Propuesta técnica pendiente de ratificación.** Usar hashes adaptativos para altas y datos semilla nuevos. Actualizar los hashes legados de cuentas activas al primer inicio válido, conservando sus credenciales.
- **BREAKING — Propuesta técnica pendiente de ratificación.** Limitar el cierre de sesión a POST, exponer solo los campos públicos de identidad y perfil y limitar las rutas genéricas de perfil a su titular, incluido el administrador, con edición solo del nombre.
- El panel y el robot de aprobación, los referidos y las API keys quedan para iteraciones posteriores.

## Capabilities

### New Capabilities

- `marketplace-auth` — registro público, sesiones, autorización del perfil y transición de credenciales.

### Modified Capabilities

## Impact

Afecta las rutas de autenticación y perfil, la configuración de sesión, el script de datos semilla y el manejo de sesión en Vue. Incluye la parametrización de la búsqueda del directorio por su acceso a la misma tabla de cuentas. Se conservan MySQL, Mailpit y las cuentas de prueba existentes.
