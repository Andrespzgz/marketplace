-- Esquema aditivo de ejecución de Marketplace. Los abonos existentes se conservan.
CREATE TABLE IF NOT EXISTS ejecuciones_agentes (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    cuenta_id BIGINT UNSIGNED NOT NULL,
    agente_id BIGINT UNSIGNED NOT NULL,
    agente_nombre VARCHAR(120) NOT NULL,
    agente_version BIGINT UNSIGNED NOT NULL,
    precio_centavos BIGINT UNSIGNED NOT NULL,
    modelo_declarado VARCHAR(100) NOT NULL,
    modelo_efectivo VARCHAR(255) NOT NULL,
    proveedor ENUM('simulador', 'openrouter') NOT NULL,
    clave_idempotencia VARBINARY(128) NOT NULL,
    huella_solicitud BINARY(32) NOT NULL,
    estado ENUM('pendiente', 'exitosa', 'fallida') NOT NULL DEFAULT 'pendiente',
    creada_en DATETIME(6) NOT NULL,
    reserva_hasta DATETIME(6) NOT NULL,
    finalizada_en DATETIME(6) NULL,
    resultado MEDIUMTEXT NULL,
    resultado_resumen VARCHAR(280) NULL,
    motivo_fallo VARCHAR(48) NULL,
    cobro_centavos BIGINT UNSIGNED NOT NULL DEFAULT 0,
    CONSTRAINT fk_ejecucion_cuenta FOREIGN KEY (cuenta_id) REFERENCES cuentas(id),
    CONSTRAINT fk_ejecucion_agente FOREIGN KEY (agente_id) REFERENCES agentes(id),
    CONSTRAINT uq_ejecucion_idempotencia UNIQUE (cuenta_id, clave_idempotencia),
    CONSTRAINT chk_ejecucion_reserva CHECK (reserva_hasta > creada_en AND agente_version > 0),
    CONSTRAINT chk_ejecucion_estado CHECK (
        (estado = 'pendiente' AND finalizada_en IS NULL AND resultado IS NULL AND resultado_resumen IS NULL
            AND motivo_fallo IS NULL AND cobro_centavos = 0)
        OR (estado = 'exitosa' AND finalizada_en IS NOT NULL AND finalizada_en < reserva_hasta
            AND resultado IS NOT NULL AND resultado_resumen IS NOT NULL AND motivo_fallo IS NULL
            AND cobro_centavos = precio_centavos)
        OR (estado = 'fallida' AND finalizada_en IS NOT NULL AND resultado IS NULL AND resultado_resumen IS NULL
            AND motivo_fallo IS NOT NULL AND cobro_centavos = 0)
    ),
    INDEX ix_ejecucion_historial (cuenta_id, id),
    INDEX ix_ejecucion_reserva_cuenta (cuenta_id, estado, reserva_hasta),
    INDEX ix_ejecucion_vencimiento (estado, reserva_hasta, id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
