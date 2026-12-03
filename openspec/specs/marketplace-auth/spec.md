# marketplace-auth Specification

## Purpose

Permitir el registro y la autenticación en Marketplace, proteger los perfiles y conservar el acceso de las cuentas existentes durante la transición de contraseñas.

## Requirements

### Requirement: Registro público de cuentas pendientes

Marketplace MUST exigir nombre, correo, contraseña y tipo de cuenta. Solo los roles desarrollador y empresa SHALL estar disponibles para el registro público. Las cuentas creadas por registro público SHALL quedar en estado `pendiente` hasta que las apruebe un administrador o el robot que simula esa función.

#### Scenario: Alta válida de cada rol público

- **WHEN** se registra una cuenta con datos válidos y rol desarrollador o empresa
- **THEN** la API devuelve 201, crea la cuenta pendiente y no inicia sesión.

#### Scenario: Datos o rol inválidos

- **WHEN** faltan campos, sus tipos o longitudes son inválidos, o el rol es administrativo o desconocido
- **THEN** la API devuelve 400 y no crea la cuenta.

#### Scenario: Correo duplicado

- **WHEN** dos altas usan el mismo correo normalizado, incluso simultáneamente
- **THEN** se crea una sola cuenta y el alta duplicada recibe 409.

### Requirement: Autenticación de cuentas activas

Marketplace MUST iniciar sesión solo tras verificar las credenciales de una cuenta activa. La identidad pública SHALL contener únicamente ID, nombre, correo y rol.

#### Scenario: Inicio válido y recarga del panel

- **WHEN** una cuenta activa de cualquiera de los tres roles ingresa con su contraseña correcta y recarga el panel
- **THEN** conserva el acceso y puede consultar su identidad pública en `/api/auth/yo`.

#### Scenario: Credenciales incorrectas

- **WHEN** el correo no existe o la contraseña no coincide
- **THEN** la API devuelve el mismo mensaje genérico con 401 y no emite una sesión nueva.

#### Scenario: Cuenta inactiva

- **WHEN** una cuenta pendiente, rechazada o suspendida presenta credenciales válidas
- **THEN** la API devuelve 403 y no emite una sesión nueva.

#### Scenario: Cuenta nueva sin aprobación

- **WHEN** una cuenta creada por registro público intenta iniciar sesión con credenciales válidas antes de recibir la aprobación por un canal autorizado
- **THEN** la API devuelve 403, la cuenta permanece en estado `pendiente` y no se emite una sesión nueva.

### Requirement: Cierre de la sesión del navegador

Marketplace MUST aceptar el cierre por POST y protegerlo contra CSRF. La interfaz SHALL reflejar el cierre confirmado por el servidor.

#### Scenario: Cierre confirmado

- **WHEN** el navegador autenticado envía un POST de cierre válido
- **THEN** el navegador queda sin sesión y las consultas posteriores a `/api/auth/yo` reciben 401.

#### Scenario: Solicitud de lectura o sin protección

- **WHEN** se solicita el cierre por GET o por POST sin protección CSRF válida
- **THEN** la API devuelve 405 para GET o 403 para el POST rechazado y conserva la sesión.

### Requirement: Autorización con rol y estado vigentes

Las rutas protegidas MUST usar la identidad, el estado y el rol vigentes en el servidor. Solo una cuenta activa SHALL acceder y, si la operación restringe roles, SHALL requerirse un rol autorizado.

#### Scenario: Sin sesión válida

- **WHEN** la sesión falta, venció o corresponde a una cuenta que dejó de estar activa
- **THEN** la API devuelve 401.

#### Scenario: Permiso por rol

- **WHEN** se evalúa una operación restringida sobre una cuenta activa
- **THEN** el servidor permite un rol autorizado y devuelve 403 para un rol insuficiente.

### Requirement: Acceso al perfil propio

Las rutas genéricas de perfil MUST limitar la lectura y edición al titular, incluido el rol administrador. La edición SHALL admitir solo el nombre y las respuestas SHALL omitir hashes y campos internos.

#### Scenario: Consulta y edición del perfil propio

- **WHEN** una cuenta activa consulta su perfil o actualiza su nombre con un valor válido
- **THEN** recibe su perfil público y el cambio se refleja en consultas posteriores.

#### Scenario: Perfil ajeno

- **WHEN** una cuenta autenticada solicita leer o editar un perfil ajeno
- **THEN** la API devuelve 403 y no revela ni modifica los datos.

#### Scenario: Campo de edición no permitido

- **WHEN** el titular solicita editar cualquier campo distinto del nombre
- **THEN** recibe 400 y no se aplican cambios parciales.

### Requirement: Protección y transición de contraseñas

Marketplace MUST almacenar contraseñas nuevas con hash adaptativo y sal individual. Durante la transición, las cuentas activas SHALL conservar su contraseña vigente y actualizar su hash legado al autenticarse.

#### Scenario: Instalación limpia

- **WHEN** se crean el administrador y las cuatro cuentas semilla de Marketplace en una base vacía
- **THEN** sus hashes son adaptativos y cada cuenta puede ingresar con la credencial configurada.

#### Scenario: Migración de una cuenta existente

- **WHEN** una cuenta activa con hash legado ingresa con su contraseña vigente
- **THEN** el hash se actualiza antes de emitir sesión y se conservan el ID, el rol, el estado y la contraseña.

#### Scenario: Contraseña incorrecta durante la transición

- **WHEN** se presenta una contraseña incorrecta para una cuenta con hash legado
- **THEN** la API devuelve 401 y deja intacto el hash almacenado.
