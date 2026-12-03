-- Catálogo de Marketplace; seguro para volver a aplicar en bases existentes.
CREATE TABLE IF NOT EXISTS agentes (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    propietario_id BIGINT UNSIGNED NOT NULL,
    nombre VARCHAR(120) NOT NULL,
    descripcion TEXT NOT NULL,
    precio_centavos BIGINT UNSIGNED NOT NULL,
    categoria VARCHAR(80) NOT NULL,
    endpoint_prueba VARCHAR(2048) NOT NULL,
    modelo VARCHAR(100) NOT NULL,
    estado ENUM('pendiente', 'rechazado', 'aprobado') NOT NULL DEFAULT 'pendiente',
    version BIGINT UNSIGNED NOT NULL DEFAULT 1,
    version_probada BIGINT UNSIGNED NULL,
    creado_en DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    actualizado_en DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
    CONSTRAINT fk_agente_propietario FOREIGN KEY (propietario_id) REFERENCES cuentas(id),
    INDEX ix_agentes_estado (estado),
    INDEX ix_agentes_propietario (propietario_id),
    CONSTRAINT chk_agente_version CHECK (version > 0),
    CONSTRAINT chk_agente_prueba CHECK (version_probada IS NULL OR version_probada <= version)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
