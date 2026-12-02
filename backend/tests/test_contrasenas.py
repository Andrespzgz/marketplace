import hashlib
import unittest
from unittest.mock import patch

from app.contrasenas import (
    ResultadoVerificacion,
    generar_hash,
    verificar_contrasena,
)


class ContrasenasTest(unittest.TestCase):
    contrasena = "Frase de prueba con ñ y café"

    def test_scrypt_verifica_contrasena_correcta_y_rechaza_incorrecta(self):
        hash_almacenado = generar_hash(self.contrasena)

        self.assertEqual(
            verificar_contrasena(self.contrasena, hash_almacenado),
            ResultadoVerificacion.VALIDA,
        )
        self.assertEqual(
            verificar_contrasena("otra contraseña", hash_almacenado),
            ResultadoVerificacion.INVALIDA,
        )

    def test_scrypt_usa_sales_individuales_y_cabe_en_mysql(self):
        primero = generar_hash(self.contrasena)
        segundo = generar_hash(self.contrasena)
        self.assertNotEqual(primero.split("$")[1], segundo.split("$")[1])

        for hash_almacenado in (primero, segundo):
            metodo, sal, _ = hash_almacenado.split("$")
            self.assertEqual(metodo, "scrypt:131072:8:1")
            self.assertEqual(len(sal), 16)
            self.assertEqual(len(hash_almacenado), 163)
            self.assertLessEqual(len(hash_almacenado), 255)
            self.assertEqual(
                verificar_contrasena(self.contrasena, hash_almacenado),
                ResultadoVerificacion.VALIDA,
            )

    def test_md5_legado_reconoce_digest_utf8_y_rechaza_incorrecta(self):
        md5_legado = hashlib.md5(self.contrasena.encode("utf-8")).hexdigest()

        self.assertEqual(
            verificar_contrasena(self.contrasena, md5_legado),
            ResultadoVerificacion.VALIDA_LEGADA,
        )
        self.assertEqual(
            verificar_contrasena("otra contraseña", md5_legado),
            ResultadoVerificacion.INVALIDA,
        )

    def test_formatos_invalidos_se_rechazan_antes_de_usar_werkzeug(self):
        metodo = "scrypt:131072:8:1"
        sal = "abcdefghijklmnop"
        digest = "a" * 128
        casos = {
            "vacío": "",
            "MD5 truncado": "a" * 31,
            "MD5 mayúsculo": "A" * 32,
            "MD5 no hexadecimal": "g" * 32,
            "algoritmo desconocido": f"otro${sal}${digest}",
            "parámetros no admitidos": f"scrypt:262144:8:1${sal}${digest}",
            "sal inválida": f"{metodo}$!{sal[1:]}${digest}",
            "digest truncado": f"{metodo}${sal}${digest[:-1]}",
            "digest no hexadecimal": f"{metodo}${sal}$g{digest[1:]}",
            "campo sobrante": f"{metodo}${sal}${digest}$extra",
        }
        with patch("app.contrasenas.check_password_hash") as verificar_scrypt:
            for caso, hash_almacenado in casos.items():
                with self.subTest(caso=caso):
                    self.assertEqual(
                        verificar_contrasena(self.contrasena, hash_almacenado),
                        ResultadoVerificacion.INVALIDA,
                    )
            verificar_scrypt.assert_not_called()

    def test_fallo_operativo_no_se_convierte_en_contrasena_invalida(self):
        hash_almacenado = f"scrypt:131072:8:1$abcdefghijklmnop${'a' * 128}"
        with patch("app.contrasenas.check_password_hash", side_effect=MemoryError):
            with self.assertRaises(MemoryError):
                verificar_contrasena(self.contrasena, hash_almacenado)
