# Guía: obtener crédito por referidos y probar una ejecución

En Marketplace, los USD 5,00 se acreditan **al dueño del código de referido** cuando la cuenta que lo usó es aprobada. La cuenta nueva queda vinculada al referidor, pero no recibe ese crédito por registrarse.

## 1. Preparar e iniciar Marketplace

Desde la raíz del proyecto:

1. Si todavía no existe `.env`, genera la configuración para Marketplace:

   ```bash
   python3 scripts/preparar_entorno.py --caso marketplace
   ```

   El script genera los secretos de sesión, del robot y de verificación. Si `.env` ya existe, consérvalo: el script no lo sobrescribe.

2. Inicia los servicios:

   ```bash
   docker compose up --build
   ```

   También puedes dejarlo en segundo plano con `docker compose up --build -d`.

3. Comprueba el estado:

   ```bash
   docker compose ps
   ```

   `backend` y `db` deben estar saludables. `seed` debe terminar con código 0; es un proceso de una sola ejecución. Abre [Marketplace](http://localhost:8080), [salud del backend](http://localhost:8080/api/salud) y [Mailpit](http://localhost:8025).

> `docker compose down -v` borra la base de datos, incluidos usuarios, referidos, créditos, agentes e historial. No lo uses para iniciar normalmente. El archivo `.env` no se debe borrar: contiene las claves que habilitan la verificación.

## 2. Obtener crédito con las cuentas de prueba

En una instalación limpia, con `CASO=marketplace` y `MARKETPLACE_VERIFICATION_KEY` configurada, `seed` crea estas cuentas para probar referidos:

- Referidor activo: `auditoria-referidor@marketplace.test`
- Solicitud pendiente vinculada a ese referidor: `auditoria-manual@marketplace.test`

Ambas usan el valor de `SEED_PASSWORD` en `.env` (por defecto, `prueba123`). La contraseña del administrador es el valor de `ADMIN_PASSWORD` (por defecto, `admin123`).

1. Ingresa como administrador, usando `ADMIN_EMAIL` y `ADMIN_PASSWORD` de `.env` (por defecto, `admin@plantilla.test` y `admin123`).
2. Abre **Aprobaciones** y aprueba `auditoria-manual@marketplace.test`. Su nombre semilla es `Li`, por lo que el robot no la aprueba automáticamente.
3. Cierra la sesión del administrador e ingresa como `auditoria-referidor@marketplace.test`.
4. Abre **Panel**. En **Referidos** debe aparecer un crédito de **USD 5,00**.
5. Si quieres revisar el correo de bienvenida de la cuenta aprobada, búscalo en Mailpit.

## 3. Obtener crédito para otra cuenta

1. Ingresa con la cuenta activa que recibirá el crédito como referidor y copia su código en **Panel → Referidos**.
2. Cierra la sesión y registra una cuenta nueva con ese código. Elige un rol público: **Desarrollador** o **Empresa**.
3. La cuenta nueva queda pendiente. Si usas un nombre de menos de tres caracteres, como `Li`, el robot no la aprobará y tendrás que aprobarla desde **Aprobaciones** como administrador. Con un perfil elegible, el robot puede aprobarla en su siguiente ciclo, aproximadamente en un minuto.
4. Inicia sesión con la cuenta que compartió el código y revisa **Panel → Referidos**. Tras la aprobación debe tener un abono único de **USD 5,00**.

El crédito se muestra en el panel del **dueño del código**, no en el panel de la cuenta recién registrada. Aprobar de nuevo una cuenta ya aprobada no vuelve a abonar los USD 5,00.

## 4. Gastar el crédito en una ejecución

La publicación de agentes es exclusiva para desarrolladores; una cuenta activa de tipo **Desarrollador** o **Empresa** puede ejecutar agentes.

1. Ingresa como desarrollador y abre **Mis agentes**.
2. Publica un agente de prueba, por ejemplo:
   - Precio: `1.20`
   - Endpoint de prueba: `https://example.test`
   - Modelo: `simulado/eco-1`
3. Ingresa como administrador y abre **Revisión de agentes**. Escribe un mensaje, pulsa **Probar modelo** y después **Aprobar**. El endpoint de prueba se registra, pero no se invoca.
4. Ingresa con la cuenta que tiene el crédito, abre **Catálogo** y pulsa **Ejecutar** en el agente aprobado.
5. Confirma el mensaje. Debes ver una respuesta simulada y un cobro de USD 1,20.
6. En **Mis ejecuciones**, verifica el detalle y el saldo. Si empezaste con USD 5,00 y ejecutaste una vez por USD 1,20, el saldo esperado es **USD 3,80**.

## Si no aparece el crédito

- Confirma que estás mirando el panel del usuario que **compartió** el código, no el del usuario que lo ingresó.
- Confirma que la cuenta referida está activa; mientras siga pendiente no se acredita el bono.
- Comprueba que el alta se hizo después de iniciar el esquema limpio y que se usó el código correcto.
- Verifica que `MARKETPLACE_VERIFICATION_KEY` no esté vacía en `.env`. En Marketplace, esa clave habilita la verificación, el flujo de referidos y las cuentas semilla para esta prueba.
- Revisa los servicios y logs:

  ```bash
  docker compose ps
  docker compose logs seed backend worker
  ```
