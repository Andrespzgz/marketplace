-- Esquema aditivo de programación y outbox de ejecuciones de Marketplace.
CREATE TABLE IF NOT EXISTS programaciones_agentes (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    agente_id BIGINT UNSIGNED NOT NULL,
    tipo ENUM('recurrente', 'condicional') NOT NULL,
    intervalo ENUM('hora', 'dia') NULL,
    umbral_centavos BIGINT UNSIGNED NULL,
    mensaje VARCHAR(4000) NOT NULL,
    estado ENUM('activa', 'pausada', 'completada', 'cancelada') NOT NULL DEFAULT 'activa',
    motivo_estado ENUM(
        'saldo_insuficiente',
        'agente_no_disponible',
        'cuenta_inactiva',
        'proveedor_no_configurado',
        'error_despacho'
    ) NULL,
    proxima_ejecucion DATETIME(6) NULL,
    evaluada_en DATETIME(6) NULL,
    ultima_ejecucion DATETIME(6) NULL,
    creada_en DATETIME(6) NOT NULL,
    actualizada_en DATETIME(6) NOT NULL,
    CONSTRAINT fk_programacion_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
    CONSTRAINT fk_programacion_agente FOREIGN KEY (agente_id) REFERENCES agentes(id),
    CONSTRAINT chk_programacion_tipo CHECK (
        (tipo = 'recurrente' AND intervalo IS NOT NULL AND umbral_centavos IS NULL
            AND proxima_ejecucion IS NOT NULL)
        OR (tipo = 'condicional' AND intervalo IS NULL AND umbral_centavos IS NOT NULL
            AND proxima_ejecucion IS NULL)
    ),
    CONSTRAINT chk_programacion_mensaje CHECK (CHAR_LENGTH(TRIM(mensaje)) BETWEEN 1 AND 4000),
    INDEX ix_programacion_recurrentes (estado, tipo, proxima_ejecucion, id),
    INDEX ix_programacion_condicionales (estado, tipo, evaluada_en, id),
    INDEX ix_programacion_propietario (cuenta_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS despachos_programados (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    programacion_id BIGINT UNSIGNED NOT NULL,
    programada_para DATETIME(6) NOT NULL,
    estado ENUM('pendiente', 'procesando', 'terminado', 'fallido', 'cancelado') NOT NULL DEFAULT 'pendiente',
    lease_hasta DATETIME(6) NULL,
    ejecucion_id BIGINT UNSIGNED NULL,
    motivo VARCHAR(48) NULL,
    creada_en DATETIME(6) NOT NULL,
    finalizada_en DATETIME(6) NULL,
    CONSTRAINT fk_despacho_programacion FOREIGN KEY (programacion_id) REFERENCES programaciones_agentes(id),
    CONSTRAINT fk_despacho_ejecucion FOREIGN KEY (ejecucion_id) REFERENCES ejecuciones_agentes(id),
    CONSTRAINT uq_despacho_programacion_fecha UNIQUE (programacion_id, programada_para),
    INDEX ix_despacho_pendiente (estado, lease_hasta, id),
    INDEX ix_despacho_programacion (programacion_id, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
