"""Casos en los que la API contesta de forma ambigua o distinta de lo esperado."""
import http.client
import unittest

from publicador.cliente import ErrorRed
from publicador.publicar import ErrorPublicacion
from tests.test_cliente import cliente
from tests.test_publicar import CUPO, Base, _urls


class TestNuncaDuplica(Base):
    def _posts_a(self, final):
        return [p for p in self.abrir.pedidos if p["metodo"] == "POST" and p["url"].endswith(final)]

    def test_http_5xx_en_media_publish_es_incierto(self):
        pub = self.armar(CUPO, {"id": "C1"}, {"status_code": "FINISHED"}, (504, {}))
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self.cal.obtener(1)["estado"], "incierto")

    def test_contenedor_ya_publicado_no_se_vuelve_a_crear(self):
        pub = self.armar(CUPO, {"status_code": "PUBLISHED"}, {"id": "C2"}, {"status_code": "FINISHED"}, {"id": "M2"})
        self.cal.actualizar(1, {"estado": "contenedor_creado", "contenedor_id": "C1"})
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self.cal.obtener(1)["estado"], "publicado")
        self.assertEqual(self._posts_a("/media") + self._posts_a("/media_publish"), [])

    def test_si_no_se_puede_verificar_el_contenedor_no_crea_otro(self):
        pub = self.armar(CUPO, TimeoutError(), {"id": "C2"}, {"status_code": "FINISHED"}, {"id": "M2"})
        self.cal.actualizar(1, {"estado": "contenedor_creado", "contenedor_id": "C1"})
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self._posts_a("/media"), [])

    def test_incierto_vencido_se_puede_volver_a_publicar(self):
        pub = self.armar({"status_code": "EXPIRED"}, CUPO, {"id": "C2"}, {"status_code": "FINISHED"}, {"id": "M2"})
        self.cal.actualizar(1, {"estado": "incierto", "contenedor_id": "C1"})
        self.assertEqual(pub.publicar(1, _urls), "M2")
        self.assertEqual(self.cal.obtener(1)["contenedor_id"], "C2")


class TestRespuestas(unittest.TestCase):
    def test_respuesta_cortada_o_sin_id_es_incierta(self):
        for r in (http.client.IncompleteRead(b""), {}):
            c, _ = cliente(r)
            with self.assertRaises(ErrorRed):
                c.publicar("C1")

    def test_perfil_plano_o_envuelto_en_data(self):
        for r in ({"user_id": "9", "username": "a"}, {"data": [{"user_id": "9", "username": "a"}]}):
            c, _ = cliente(r)
            self.assertEqual(c.perfil()["user_id"], "9")


if __name__ == "__main__":
    unittest.main()
