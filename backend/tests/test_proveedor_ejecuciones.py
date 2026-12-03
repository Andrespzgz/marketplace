import json
import unittest
from unittest.mock import MagicMock, patch

import requests
from flask import Flask
from werkzeug.exceptions import HTTPException

from app import proveedor_ejecuciones as proveedor


class ProveedorEjecucionesTest(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            CASO={"api_externa": {"url_simulador": "http://mock-api:9000/openrouter/api/v1"}},
            EJECUCION_PROVEEDOR="simulador",
            OPENROUTER_API_KEY="credencial-ficticia-openrouter",
            OPENROUTER_MODELOS={"simulado/eco-1": "proveedor/modelo"},
        )

    def test_resuelve_simulador_y_correspondencia_real(self):
        with self.app.app_context():
            self.assertEqual(proveedor.resolver_modelo("simulado/eco-1"), ("simulador", "simulado/eco-1"))
            self.app.config["EJECUCION_PROVEEDOR"] = "openrouter"
            self.assertEqual(proveedor.resolver_modelo("simulado/eco-1"), ("openrouter", "proveedor/modelo"))
            with self.assertRaises(HTTPException) as error:
                proveedor.resolver_modelo("simulado/lento-1")
            self.assertEqual(error.exception.code, 503)

    @staticmethod
    def respuesta(datos):
        respuesta = MagicMock(status_code=200)
        respuesta.__enter__.return_value = respuesta
        respuesta.iter_content.return_value = [json.dumps(datos).encode()]
        return respuesta

    @patch("app.proveedor_ejecuciones.requests.post")
    def test_proveedor_real_usa_una_sola_llamada_y_su_credencial(self, post):
        post.return_value = self.respuesta({"choices": [{"message": {"role": "assistant", "content": "Hola"}}]})
        with self.app.app_context():
            self.assertEqual(proveedor.invocar("openrouter", "proveedor/modelo", "mensaje"), "Hola")
        post.assert_called_once()
        self.assertEqual(post.call_args.args, (proveedor.OPENROUTER_URL,))
        self.assertEqual(post.call_args.kwargs["json"]["model"], "proveedor/modelo")
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer credencial-ficticia-openrouter")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])

    @patch("app.proveedor_ejecuciones.requests.post")
    def test_fallo_o_respuesta_invalida_sin_reintento(self, post):
        with self.app.app_context():
            post.side_effect = requests.Timeout
            with self.assertRaisesRegex(proveedor.FalloProveedor, "^tiempo_agotado$"):
                proveedor.invocar("simulador", "simulado/eco-1", "mensaje")
            post.assert_called_once()
            post.reset_mock(side_effect=True)
            post.return_value = self.respuesta({"choices": [{"message": {"role": "assistant", "content": ""}}]})
            with self.assertRaisesRegex(proveedor.FalloProveedor, "^respuesta_invalida$"):
                proveedor.invocar("simulador", "simulado/eco-1", "mensaje")
            post.assert_called_once()
