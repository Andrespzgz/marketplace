# Tasks

## 1. Registro y almacenamiento de contraseñas

- [x] 1.1 Crear un módulo de contraseñas compartido por registro, login y `seed`. Verificar la compatibilidad de lectura con ambos formatos, el uso de sales individuales y que el hash nuevo cabe en MySQL. Medir el costo en Docker.
- [ ] 1.2 Actualizar las altas y `seed` para escribir hashes adaptativos. Verificar que repetir `seed` conserva las cuentas existentes y que una base limpia recibe una cuenta de administrador y cuatro cuentas de prueba activas.
- [ ] 1.3 Validar en Flask los campos de alta y los roles públicos de Marketplace. Conservar la confirmación en Mailpit y comprobar el alta pendiente, el rechazo de datos inválidos y la respuesta 409 ante correos duplicados, incluidos registros concurrentes.

## 2. Inicio, cierre y protección de sesión

- [ ] 2.1 Parametrizar la búsqueda por correo, verificar credenciales y actualizar el hash legado de forma condicionada. Verificar que solo ingresan cuentas activas, que una cuenta pendiente con credenciales válidas recibe 403 y conserva su estado sin obtener sesión, que un intento inválido deja intacto el registro y que la migración conserva la identidad y permite un segundo ingreso.
- [ ] 2.2 Configurar el secreto, la cookie y el cierre por POST. Validar el origen de las escrituras de autenticación y perfil y acotar CORS. Verificar los atributos de la cookie, el rechazo del cierre por GET o por POST sin protección válida y el 401 posterior a un cierre válido.
- [ ] 2.3 Limitar el cuerpo de las peticiones y los intentos de ingreso, y dejar las trazas internas en los logs. Verificar el límite en Gunicorn y comprobar que los errores públicos omiten trazas y credenciales.

## 3. Autorización y perfil

- [ ] 3.1 Resolver una vez por solicitud la cuenta activa y el rol vigente. Probar los decoradores con una sesión ausente, una cuenta desactivada, un rol permitido y un rol insuficiente.
- [ ] 3.2 Limitar lectura y edición al titular, admitir solo el nombre y exponer únicamente el perfil público. Verificar que la lectura y edición del perfil propio funcionan, que los accesos ajenos reciben 403 y que los campos prohibidos reciben 400 sin cambios parciales.
- [ ] 3.3 Parametrizar la búsqueda del directorio y verificar que sigue mostrando solo cuentas activas dentro de su comportamiento previsto.

## 4. Integración web y verificación de despliegue

- [ ] 4.1 Recuperar la sesión de Vue mediante `/api/auth/yo`, borrar el objeto legado de `localStorage` y mostrar nombres y errores como texto. Verificar la recarga del panel, el acceso sin sesión y la interfaz ante éxito o fallo del cierre.
- [ ] 4.2 Validar los flujos desde Vue vía nginx y el proxy de Vite. Comprobar que el inicio, el acceso al perfil y el cierre funcionan con las cookies y los controles de origen.
- [ ] 4.3 Validar una instalación limpia y una actualización sobre un volumen de prueba existente. Comprobar el acceso del administrador y las cuatro cuentas semilla, la conservación de registros y el cambio de hash solo tras un ingreso válido. Documentar el procedimiento de respaldo, reversión compatible y retiro de MD5.
