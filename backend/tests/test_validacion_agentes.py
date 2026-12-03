import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("validacion_agentes", Path(__file__).parents[1] / "app" / "validacion_agentes.py")
modulo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(modulo)


class ValidacionAgentesTest(unittest.TestCase):
    def datos(self, **cambios):
        return {**{"nombre": "Agente", "descripcion": "Descripción", "precio": "0.00",
                   "categoria": "Texto", "endpoint_prueba": "https://ejemplo.test/prueba",
                   "modelo": "simulado/eco-1"}, **cambios}

    def test_modelos_y_precios(self):
        for modelo in modulo.MODELOS:
            self.assertEqual(modulo.validar_agente(self.datos(modelo=modelo))["precio_centavos"], 0)
        self.assertEqual(modulo.validar_agente(self.datos(precio="12.34"))["precio_centavos"], 1234)
        for precio in ("-1", "1.001", "NaN", True, "", "1e4"):
            with self.subTest(precio=precio), self.assertRaises(ValueError):
                modulo.validar_agente(self.datos(precio=precio))

    def test_campos_modelo_y_url_invalidos(self):
        for cambios in ({"nombre": " "}, {"modelo": "real/modelo"}, {"endpoint_prueba": "javascript:alert(1)"},
                        {"endpoint_prueba": "https://usuario:clave@example.test"}, {"endpoint_prueba": "https://"}):
            with self.subTest(cambios=cambios), self.assertRaises(ValueError):
                modulo.validar_agente(self.datos(**cambios))


if __name__ == "__main__":
    unittest.main()
