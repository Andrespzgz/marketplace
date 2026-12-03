import unittest
from hashlib import sha256
from unittest.mock import patch

from flask import Flask, g

from app.seguridad_api import credencial_api_requerida


class CredencialApiTest(unittest.TestCase):
    def setUp(self):
        app = Flask(__name__)

        @app.get("/privado")
        @credencial_api_requerida
        def privado():
            return {"cuenta": g.cuenta_api_id}

        self.cliente = app.test_client()

    @patch("app.seguridad_api.consultar")
    def test_ausente_o_mal_formada_no_consulta(self, consultar):
        for encabezado in ({}, {"Authorization": "Basic mp_prueba"}, {"Authorization": "Bearer mp_a b"}):
            self.assertEqual(self.cliente.get("/privado", headers=encabezado).status_code, 401)
        consultar.assert_not_called()

    @patch("app.seguridad_api.revertir")
    @patch("app.seguridad_api.consultar", return_value=None)
    def test_desconocida_o_inactiva_no_accede(self, consultar, revertir):
        respuesta = self.cliente.get("/privado", headers={"Authorization": "Bearer mp_prueba"})
        self.assertEqual(respuesta.status_code, 401)
        sql, parametros = consultar.call_args.args
        self.assertIn("c.estado = 'activo'", sql)
        self.assertEqual(parametros, (sha256(b"mp_prueba").hexdigest(),))
        revertir.assert_called_once()

    @patch("app.seguridad_api.revertir")
    @patch("app.seguridad_api.consultar", return_value={"id": 53})
    def test_identidad_proviene_de_la_credencial(self, consultar, revertir):
        respuesta = self.cliente.get("/privado?cuenta=7", headers={"Authorization": "Bearer mp_prueba"})
        self.assertEqual(respuesta.json, {"cuenta": 53})
