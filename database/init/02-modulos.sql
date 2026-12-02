-- Esquema aditivo de registro y verificación de Marketplace.
CREATE TABLE IF NOT EXISTS verificaciones_cuenta (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    actor ENUM('administrador', 'robot') NOT NULL,
    administrador_id BIGINT UNSIGNED NULL,
    aprobada_en DATETIME(6) NOT NULL,
    FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
    FOREIGN KEY (administrador_id) REFERENCES cuentas(id),
    CHECK ((actor = 'administrador' AND administrador_id IS NOT NULL)
        OR (actor = 'robot' AND administrador_id IS NULL))
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS credenciales_api (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    verificador CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    FOREIGN KEY (cuenta_id) REFERENCES verificaciones_cuenta(cuenta_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS codigos_referido (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    codigo VARCHAR(32) CHARACTER SET ascii COLLATE ascii_bin NOT NULL UNIQUE,
    FOREIGN KEY (cuenta_id) REFERENCES cuentas(id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS vinculaciones_referido (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    referidor_id BIGINT UNSIGNED NOT NULL,
    FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
    FOREIGN KEY (referidor_id) REFERENCES codigos_referido(cuenta_id),
    CHECK (cuenta_id <> referidor_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS abonos_referido (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    centavos_usd INT UNSIGNED NOT NULL,
    creado_en DATETIME(6) NOT NULL,
    FOREIGN KEY (cuenta_id) REFERENCES vinculaciones_referido(cuenta_id),
    FOREIGN KEY (cuenta_id) REFERENCES verificaciones_cuenta(cuenta_id),
    CHECK (centavos_usd = 500)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS correos_bienvenida (
    cuenta_id BIGINT UNSIGNED PRIMARY KEY,
    secreto_cifrado VARBINARY(512) NULL,
    intentos TINYINT UNSIGNED NOT NULL DEFAULT 0,
    estado ENUM('pendiente', 'enviado', 'agotado') NOT NULL DEFAULT 'pendiente',
    siguiente_en DATETIME(6) NOT NULL,
    reserva CHAR(32) CHARACTER SET ascii COLLATE ascii_bin NULL,
    reserva_hasta DATETIME(6) NULL,
    FOREIGN KEY (cuenta_id) REFERENCES credenciales_api(cuenta_id),
    INDEX ix_correos_pendientes (estado, siguiente_en)
) ENGINE=InnoDB;
