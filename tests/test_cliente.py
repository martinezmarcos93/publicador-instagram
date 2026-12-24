import unittest
import urllib.error

from publicador.cliente import ClienteInstagram, ErrorApi, ErrorContenedor, ErrorRed
from tests.falsos import Abrir


def cliente(*respuestas):
    abrir = Abrir(*respuestas)
    return ClienteInstagram("123", "TOKEN", abrir=abrir, dormir=lambda s: None), abrir


class TestCliente(unittest.TestCase):
    def test_imagen_simple_usa_bearer_y_json(self):
        c, abrir = cliente({"id": "C1"})
        self.assertEqual(c.crear_contenedor_imagen("https://x/1.jpg", "hola"), "C1")
        p = abrir.pedidos[0]
        self.assertEqual(p["url"], "https://graph.instagram.com/v27.0/123/media")
        self.assertEqual(p["auth"], "Bearer TOKEN")
        self.assertEqual(p["cuerpo"], {"image_url": "https://x/1.jpg", "caption": "hola"})

    def test_item_de_carrusel_no_lleva_caption(self):
        c, abrir = cliente({"id": "I1"})
        c.crear_contenedor_imagen("https://x/1.jpg", "ignorado", es_item_carrusel=True)
        self.assertEqual(abrir.pedidos[0]["cuerpo"], {"image_url": "https://x/1.jpg", "is_carousel_item": True})

    def test_carrusel_une_hijos_y_valida_cantidad(self):
        c, abrir = cliente({"id": "CAR"})
        self.assertEqual(c.crear_contenedor_carrusel(["a", "b"], "cap"), "CAR")
        self.assertEqual(abrir.pedidos[0]["cuerpo"], {"media_type": "CAROUSEL", "children": "a,b", "caption": "cap"})
        with self.assertRaises(ValueError):
            c.crear_contenedor_carrusel(["solo"])
        with self.assertRaises(ValueError):
            c.crear_contenedor_carrusel([str(i) for i in range(21)])

    def test_publicar_envia_creation_id(self):
        c, abrir = cliente({"id": "MEDIA"})
        self.assertEqual(c.publicar("C1"), "MEDIA")
        self.assertEqual(abrir.pedidos[0]["cuerpo"], {"creation_id": "C1"})
        self.assertTrue(abrir.pedidos[0]["url"].endswith("/123/media_publish"))

    def test_espera_hasta_finished(self):
        c, abrir = cliente({"status_code": "IN_PROGRESS"}, {"status_code": "IN_PROGRESS"}, {"status_code": "FINISHED"})
        self.assertEqual(c.esperar_contenedor("C1"), "FINISHED")
        self.assertEqual(len(abrir.pedidos), 3)

    def test_error_o_expirado_levanta(self):
        for estado in ("ERROR", "EXPIRED"):
            c, _ = cliente({"status_code": estado})
            with self.assertRaises(ErrorContenedor):
                c.esperar_contenedor("C1")

    def test_espera_con_tope(self):
        c, _ = cliente(*[{"status_code": "IN_PROGRESS"}] * 20)
        with self.assertRaises(ErrorContenedor):
            c.esperar_contenedor("C1", intervalo=60, maximo=120)

    def test_error_de_api_conserva_codigo_y_mensaje(self):
        c, _ = cliente((400, {"error": {"message": "Invalid image", "code": 9004, "error_subcode": 2207052}}))
        with self.assertRaises(ErrorApi) as ctx:
            c.crear_contenedor_imagen("https://x/1.jpg")
        self.assertEqual((ctx.exception.status, ctx.exception.codigo, ctx.exception.subcodigo), (400, 9004, 2207052))
        self.assertIn("Invalid image", str(ctx.exception))

    def test_corte_de_red_es_error_distinto_de_rechazo(self):
        c, _ = cliente(urllib.error.URLError("corte"))
        with self.assertRaises(ErrorRed):
            c.publicar("C1")
        c, _ = cliente(TimeoutError())
        with self.assertRaises(ErrorRed):
            c.publicar("C1")

    def test_refrescar_token_pide_ig_refresh_token(self):
        c, abrir = cliente({"access_token": "NUEVO", "token_type": "bearer", "expires_in": 5183944})
        self.assertEqual(c.refrescar_token(), ("NUEVO", 5183944))
        url = abrir.pedidos[0]["url"]
        self.assertTrue(url.startswith("https://graph.instagram.com/refresh_access_token?"))
        self.assertIn("grant_type=ig_refresh_token", url)

    def test_el_token_no_aparece_en_mensajes_de_error(self):
        c, _ = cliente(urllib.error.URLError("fallo token=TOKEN"))
        with self.assertRaises(ErrorRed) as ctx:
            c.refrescar_token()
        self.assertNotIn("TOKEN", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
