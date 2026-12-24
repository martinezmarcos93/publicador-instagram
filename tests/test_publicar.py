import contextlib
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path

from PIL import Image

from publicador import config as cfg
from publicador import medios
from publicador.calendario import Calendario
from publicador.cliente import ClienteInstagram
from publicador.publicar import ErrorPublicacion, Publicador
from tests.falsos import Abrir


@contextlib.contextmanager
def _urls(post, rutas):
    yield [f"https://pub.example/{r.parent.name}/{r.name}" for r in rutas]


class Base(unittest.TestCase):
    def armar(self, *respuestas, imagenes=1, caption="Hola\n\n#A #B"):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        raiz = Path(self.tmp.name)
        c = cfg.Config("123", "T", "v25.0", "graph.instagram.com", "", "", raiz / ".env", raiz)
        (c.dir_contenido / "posts" / "01").mkdir(parents=True)
        (c.dir_contenido / "posts" / "01" / "caption.txt").write_text(caption, encoding="utf-8")
        c.dir_origen.mkdir(parents=True)
        nombres = []
        for i in range(imagenes):
            n = f"01-{chr(65 + i)}.png"
            Image.new("RGB", (1122, 1402), "white").save(c.dir_origen / n)
            nombres.append(n)
        cal = Calendario(c.ruta_calendario)
        cal.crear({"id": 1, "titulo": "t", "caption": "posts/01/caption.txt", "imagenes": nombres})
        medios.preparar_post(cal.obtener(1), c.dir_origen, c.dir_media)
        self.abrir = Abrir(*respuestas)
        cliente = ClienteInstagram("123", "T", abrir=self.abrir, dormir=lambda s: None)
        self.cal = cal
        return Publicador(c, cliente, cal)


CUPO = {"data": [{"quota_usage": 0}]}


class TestPublicar(Base):
    def test_imagen_simple_de_punta_a_punta(self):
        pub = self.armar(CUPO, {"id": "C1"}, {"status_code": "FINISHED"}, {"id": "M1"})
        self.assertEqual(pub.publicar(1, _urls), "M1")
        p = self.cal.obtener(1)
        self.assertEqual((p["estado"], p["media_id"], p["contenedor_id"]), ("publicado", "M1", "C1"))
        self.assertTrue(p["publicado_en"])
        self.assertEqual(self.abrir.pedidos[1]["cuerpo"]["image_url"], "https://pub.example/01/01.jpg")
        self.assertEqual(self.abrir.pedidos[1]["cuerpo"]["caption"], "Hola\n\n#A #B")

    def test_carrusel_crea_hijos_y_luego_el_contenedor(self):
        pub = self.armar(CUPO, {"id": "H1"}, {"status_code": "FINISHED"}, {"id": "H2"}, {"status_code": "FINISHED"},
                         {"id": "CAR"}, {"status_code": "FINISHED"}, {"id": "M2"}, imagenes=2)
        self.assertEqual(pub.publicar(1, _urls), "M2")
        cuerpos = [p["cuerpo"] for p in self.abrir.pedidos if p["metodo"] == "POST"]
        self.assertTrue(cuerpos[0]["is_carousel_item"] and cuerpos[1]["is_carousel_item"])
        self.assertEqual(cuerpos[2], {"media_type": "CAROUSEL", "children": "H1,H2", "caption": "Hola\n\n#A #B"})

    def test_no_publica_dos_veces(self):
        pub = self.armar()
        self.cal.actualizar(1, {"estado": "publicado", "media_id": "M1"})
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self.abrir.pedidos, [])

    def test_marcador_sin_completar_bloquea(self):
        pub = self.armar(caption="Texto [COMPLETAR: dato]")
        with self.assertRaises(ErrorPublicacion) as ctx:
            pub.publicar(1, _urls)
        self.assertIn("COMPLETAR", str(ctx.exception))
        self.assertEqual(self.abrir.pedidos, [])

    def test_sin_jpeg_preparado_bloquea(self):
        pub = self.armar()
        for j in pub.rutas_jpeg(self.cal.obtener(1)):
            j.unlink()
        self.assertTrue(any("preparar" in x for x in pub.revisar(self.cal.obtener(1))))

    def test_rechazo_de_la_api_deja_el_contenedor_para_reintentar(self):
        pub = self.armar(CUPO, {"id": "C1"}, {"status_code": "FINISHED"}, (400, {"error": {"message": "no"}}))
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        p = self.cal.obtener(1)
        self.assertEqual((p["estado"], p["contenedor_id"]), ("contenedor_creado", "C1"))

    def test_reintento_reusa_contenedor_sin_crear_otro(self):
        pub = self.armar(CUPO, {"status_code": "FINISHED"}, {"id": "M1"})
        self.cal.actualizar(1, {"estado": "contenedor_creado", "contenedor_id": "C1"})
        self.assertEqual(pub.publicar(1, _urls), "M1")
        urls = [p["url"] for p in self.abrir.pedidos]
        self.assertFalse(any(u.endswith("/123/media") for u in urls))

    def test_corte_en_media_publish_queda_incierto_y_no_reintenta(self):
        pub = self.armar(CUPO, {"id": "C1"}, {"status_code": "FINISHED"}, urllib.error.URLError("corte"))
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self.cal.obtener(1)["estado"], "incierto")
        self.assertEqual(len([p for p in self.abrir.pedidos if p["url"].endswith("media_publish")]), 1)

    def test_incierto_que_si_se_publico_se_corrige_sin_republicar(self):
        pub = self.armar({"status_code": "PUBLISHED"})
        self.cal.actualizar(1, {"estado": "incierto", "contenedor_id": "C1"})
        with self.assertRaises(ErrorPublicacion):
            pub.publicar(1, _urls)
        self.assertEqual(self.cal.obtener(1)["estado"], "publicado")
        self.assertFalse(any(p["url"].endswith("media_publish") for p in self.abrir.pedidos))

    def test_incierto_que_no_se_publico_vuelve_a_contenedor_creado(self):
        pub = self.armar({"status_code": "FINISHED"}, CUPO, {"status_code": "FINISHED"}, {"id": "M1"})
        self.cal.actualizar(1, {"estado": "incierto", "contenedor_id": "C1"})
        self.assertEqual(pub.publicar(1, _urls), "M1")


class TestMedios(unittest.TestCase):
    def test_conversion_y_validacion(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            Image.new("RGBA", (1122, 1402), (255, 0, 0, 128)).save(t / "a.png")
            j = medios.convertir_a_jpeg(t / "a.png", t / "o" / "a.jpg")
            self.assertEqual(medios.validar_jpeg(j), [])
            with Image.open(j) as im:   # rojo al 50 % sobre blanco, no sobre negro
                self.assertGreater(im.getpixel((5, 5))[1], 100)
            Image.new("RGB", (3000, 3000), "white").save(t / "grande.png")
            j = medios.convertir_a_jpeg(t / "grande.png", t / "o" / "g.jpg")
            self.assertEqual(medios.validar_jpeg(j), [])
            Image.new("RGB", (1000, 2000), "white").save(t / "alto.jpg")
            self.assertEqual(len(medios.validar_jpeg(t / "alto.jpg")), 1)
            Image.new("RGB", (100, 100), "white").save(t / "chico.jpg")
            self.assertEqual(len(medios.validar_jpeg(t / "chico.jpg")), 1)


class TestConfig(unittest.TestCase):
    def test_guardar_variables_conserva_lo_demas_y_cierra_permisos(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = Path(t) / "c" / ".env"
            cfg.guardar_variables(ruta, {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "a"})
            cfg.guardar_variables(ruta, {"IG_ACCESS_TOKEN": "b", "IG_TOKEN_VENCE": "2026-12-01"})
            self.assertEqual(cfg.leer_env(ruta), {"IG_USER_ID": "1", "IG_ACCESS_TOKEN": "b", "IG_TOKEN_VENCE": "2026-12-01"})
            if os.name == "posix":
                self.assertEqual(ruta.stat().st_mode & 0o777, 0o600)
            c = cfg.cargar(raiz=Path(t), entorno={}, ruta_env=ruta)
            self.assertEqual((c.ig_user_id, c.token), ("1", "b"))
            with self.assertRaises(cfg.ErrorConfig):
                cfg.cargar(raiz=Path(t), entorno={}, ruta_env=Path(t) / "no.env").exigir_credenciales()


if __name__ == "__main__":
    unittest.main()
