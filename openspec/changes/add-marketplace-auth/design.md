# Design

## Context

El backend Flask ya dispone de un blueprint de autenticación, decoradores y consultas parametrizadas reutilizables. El registro y `seed` generan MD5, y `seed` omite las filas que ya existen. La sesión firmada contiene datos del usuario y Vue consulta la presencia de la cookie desde JavaScript. MySQL ya ofrece una restricción única de correo y una columna `password_hash` de 255 caracteres.

## Goals / Non-Goals

- Mantener Flask, Vue y MySQL con cambios acotados. Compartir la política de contraseñas entre registro, login y datos semilla, y comprobar autorización en el servidor.
- Conservar las cuentas y credenciales existentes durante la transición.
- El diseño de esta entrega cubre la sesión del navegador actual. La revocación global y los flujos de aprobación, referidos y API keys quedan fuera del alcance acordado.

## Decisiones técnicas propuestas

Las decisiones técnicas de esta sección están pendientes de ratificación por el grupo.

1. **Registro y acceso a datos.** Validar el rol con la configuración de Marketplace y exigir `registro_publico` antes de crear una cuenta. Validar tipos y longitudes dentro de los límites del esquema. La restricción única de MySQL resuelve la concurrencia y la API traduce el duplicado a 409. Usar parámetros SQL para el correo y la búsqueda del directorio. El perfil usa una sentencia fija para modificar el nombre.
2. **Identidad y permisos.** Guardar el identificador en la sesión y cargar una vez por solicitud la cuenta activa y su rol vigente. Reutilizar los decoradores de autenticación y rol. El perfil comprueba además la titularidad. Usar una representación pública con ID, nombre, correo y rol. Las pruebas del decorador pueden cubrir un permiso restringido sin introducir una ruta administrativa.
3. **Sesión web.** Mantener la cookie firmada de Flask, con secreto propio por entorno, `HttpOnly`, `SameSite=Lax` y `Secure` en HTTPS. Mantener una configuración explícita para desarrollo local por HTTP. Limpiar la sesión anterior al autenticar. Vue recupera identidad desde `/api/auth/yo`, elimina la entrada legada de `localStorage` y usa estado en memoria. El cierre requiere POST y la interfaz informa un fallo de comunicación. Servir SPA y API bajo el mismo origen en nginx y usar un proxy del mismo origen en Vite. Exigir JSON y validar el origen permitido para solicitudes de escritura de este flujo. Retirar la reflexión dinámica de CORS.
4. **Contraseñas.** Usar un módulo pequeño compartido por las rutas y `seed`. Emplear scrypt con sal individual y parámetros explícitos mediante Werkzeug, ya incluido. Verificar el costo en Docker y comprobar que la representación cabe en la columna actual. Argon2id es una alternativa si el grupo prefiere añadir una dependencia. La verificación MD5 se admite temporalmente para hashes legados reconocibles, con comparación en tiempo constante y solo para verificar credenciales existentes.
5. **Migración al iniciar sesión.** Consultar por correo y verificar la contraseña en la aplicación. Tras el ingreso válido de una cuenta activa, calcular el hash adaptativo a partir de la contraseña presentada y actualizarlo de forma condicionada al hash anterior. Si hubo una actualización concurrente, recargar y verificar el valor vigente antes de emitir sesión. Si falla la persistencia, devolver un error controlado. Recrear el volumen perdería datos, y actualizar desde las variables de `seed` podría reemplazar credenciales vigentes.

## Risks / Trade-offs

- **SQL no parametrizado, escalada de rol y acceso a cuentas ajenas** → Validar roles en registro, usar parámetros y comprobar propiedad y campos editables en Flask.
- **Exposición de hashes o scripts en el navegador** → Responder con campos públicos, eliminar el objeto legado de almacenamiento local, mostrar datos y errores como texto y reservar las trazas para los logs.
- **CSRF y estado de sesión desactualizado** → Validar orígenes de las escrituras, revalidar rol y estado en el servidor y probar el cierre desde Vue. El cierre elimina la cookie del navegador actual. Una copia previa de una cookie firmada puede seguir siendo válida hasta que expire, cambie el secreto o la cuenta pierda acceso.
- **Costo de scrypt y abuso del login** → Medir el costo en Docker, acotar el cuerpo y los campos de entrada y configurar un límite de intentos. Verificar el comportamiento con los procesos de Gunicorn.
- **Hashes MD5 que persisten en cuentas sin uso** → Medir cuántos quedan sin registrar credenciales ni hashes, acordar el retiro del verificador legado y coordinar el restablecimiento de cuentas pendientes de migrar. Rotar credenciales si hay evidencia de exposición.

## Migration Plan

1. Verificar una base limpia y otra con datos semilla legados en entornos de prueba. Preparar un respaldo antes del despliegue sobre un volumen existente.
2. Desplegar el lector de ambos formatos y usar el formato nuevo para toda escritura. Mantener el volumen y ejecutar `seed` de forma idempotente.
3. Verificar el acceso del administrador y las cuatro cuentas semilla con sus credenciales previas. Confirmar que el primer ingreso válido actualiza el hash y que el segundo usa el formato nuevo.
4. Si es preciso revertir cambios de interfaz o sesión, conservar una versión del backend que entienda los dos formatos. Una versión que solo entiende MD5 impediría el acceso a las cuentas ya migradas. Rotar el secreto de firma si el entorno usaba el valor de plantilla, lo que exigirá volver a ingresar.
