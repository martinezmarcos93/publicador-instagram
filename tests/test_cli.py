import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

from publicador import cli
from publicador import config as cfg
from publicador.calendario import Calendario
from publicador.cliente import ClienteInstagram, ErrorApi


class TestCli(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.raiz = Path(tmp.name)
        self.c = cfg.cargar(raiz=self.raiz, entorno={}, ruta_env=self.raiz / "cfg" / ".env")
        self.cal = Calendario(self.c.ruta_calendario)
        for parche in (mock.patch.object(cfg, "cargar", return_value=self.c), mock.patch.object(cli.registro, "configurar")):
            parche.start()
            self.addCleanup(parche.stop)
        (self.raiz / "t.txt").write_text("Título ñandú\n\n#uno", encoding="utf-8")
        for n in ("a.png", "b.jpg"):
            Image.new("RGB", (1080, 1350), "white").save(self.raiz / n)

    def correr(self, *args):
        salida = io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(salida):
            codigo = cli.main([str(a) for a in args])
        return codigo, salida.getvalue()

    def crear(self, *imagenes):
        return self.correr("crear", "--texto", self.raiz / "t.txt", "--imagenes", *[self.raiz / i for i in imagenes])

    def test_crear_y_simulacro_sin_credenciales_ni_red(self):
        self.assertEqual(self.crear("b.jpg", "a.png")[0], 0)
        self.assertEqual(self.cal.obtener(1)["imagenes"], ["01-A-b.jpg", "01-B-a.png"])
        with mock.patch.object(ClienteInstagram, "_pedir", side_effect=AssertionError("usó la red")):
            codigo, salida = self.correr("publicar", 1)
        self.assertEqual(codigo, 0)
        self.assertIn("Título ñandú", salida)
        self.assertIn("Simulacro", salida)
        self.crear("a.png")
        self.assertEqual([p["id"] for p in self.cal.listar()], [1, 2])

    def test_crear_con_imagen_inexistente_no_deja_nada(self):
        codigo, salida = self.crear("no.png")
        self.assertEqual(codigo, 1)
        self.assertIn("no.png", salida)
        self.assertEqual(self.cal.listar(), [])

    def test_crear_no_pisa_un_post_existente(self):
        self.crear("a.png")
        codigo, _ = self.correr("crear", "--id", 1, "--texto", self.raiz / "t.txt", "--imagenes", self.raiz / "b.jpg")
        self.assertEqual(codigo, 1)
        self.assertEqual(self.cal.obtener(1)["imagenes"], ["01-A-a.png"])

    def test_marcar_pendiente_limpia_el_contenedor(self):
        self.crear("a.png")
        self.cal.actualizar(1, {"estado": "incierto", "contenedor_id": "C1"})
        self.correr("marcar", 1, "pendiente")
        p = self.cal.obtener(1)
        self.assertEqual((p["estado"], p["contenedor_id"]), ("pendiente", None))

    def test_configurar_guarda_solo_si_el_token_sirve(self):
        with mock.patch.object(cli.getpass, "getpass", return_value="SECRETO"):
            with mock.patch.object(ClienteInstagram, "perfil", side_effect=ErrorApi("inválido")):
                self.assertEqual(self.correr("configurar")[0], 1)
            self.assertFalse(self.c.ruta_env.exists())
            with mock.patch.object(ClienteInstagram, "perfil", return_value={"user_id": "9", "username": "ana"}):
                codigo, salida = self.correr("configurar")
        self.assertEqual(codigo, 0)
        self.assertNotIn("SECRETO", salida)
        self.assertEqual(cfg.leer_env(self.c.ruta_env), {"IG_USER_ID": "9", "IG_ACCESS_TOKEN": "SECRETO"})

    def test_conexion_acepta_los_tipos_de_cuenta_documentados(self):
        self.c = cfg.Config("9", "T", "v27.0", "h", "", "", self.c.ruta_env, self.raiz)
        with mock.patch.object(cfg, "cargar", return_value=self.c), \
                mock.patch.object(ClienteInstagram, "limite_publicacion", return_value={}):
            for tipo, avisa in (("Business", False), ("Media_Creator", False), ("Personal", True)):
                with mock.patch.object(ClienteInstagram, "perfil", return_value={"account_type": tipo}):
                    self.assertEqual("ATENCIÓN" in self.correr("conexion")[1], avisa, tipo)


if __name__ == "__main__":
    unittest.main()
