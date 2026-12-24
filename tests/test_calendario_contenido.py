import tempfile
import unittest
import zipfile
from pathlib import Path

from publicador import contenido
from publicador.calendario import Calendario


class TestCalendario(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cal = Calendario(Path(self.tmp.name) / "c.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_crud_completo(self):
        self.assertFalse(self.cal.existe(1))
        self.cal.crear({"id": 2, "titulo": "b"})
        self.cal.crear({"id": 1, "titulo": "a"})
        self.assertTrue(self.cal.existe(1))
        self.assertEqual([p["id"] for p in self.cal.listar()], [1, 2])
        self.assertEqual(self.cal.obtener(1)["estado"], "pendiente")
        self.cal.actualizar(1, {"estado": "publicado"})
        self.assertEqual([p["id"] for p in self.cal.listar("publicado")], [1])
        self.cal.eliminar(1)
        self.assertFalse(self.cal.existe(1))

    def test_errores(self):
        self.cal.crear({"id": 1})
        with self.assertRaises(ValueError):
            self.cal.crear({"id": 1})
        with self.assertRaises(ValueError):
            self.cal.actualizar(1, {"estado": "inventado"})
        with self.assertRaises(KeyError):
            self.cal.obtener(99)
        with self.assertRaises(KeyError):
            self.cal.eliminar(99)


class TestContenido(unittest.TestCase):
    def test_cta_va_antes_de_los_hashtags(self):
        r = contenido.construir_caption("Texto.\n\n#A #B", "Escribime por WhatsApp.")
        self.assertEqual(r, "Texto.\n\nEscribime por WhatsApp.\n\n#A #B")
        self.assertEqual(contenido.construir_caption("Texto.", ""), "Texto.")

    def test_detecta_marcadores_y_largo(self):
        self.assertEqual(len(contenido.problemas_caption("a [COMPLETAR: algo]")), 1)
        self.assertEqual(len(contenido.problemas_caption("x" * 2201)), 1)
        self.assertEqual(contenido.problemas_caption("ok #uno"), [])

    def test_agrupa_imagenes_por_prefijo_y_letra(self):
        with tempfile.TemporaryDirectory() as t:
            for n in ("03-B-b.png", "03-A-a.png", "01-x.png", "otro.png"):
                (Path(t) / n).write_bytes(b"")
            g = contenido.agrupar_imagenes(Path(t))
        self.assertEqual(g, {1: ["01-x.png"], 3: ["03-A-a.png", "03-B-b.png"]})

    def test_guia_docx_prefiere_la_version_en_castellano(self):
        lineas = ["Post 1", "TEXTO DEL POST", "Hola", "#A", "PROMPT PARA LA IMAGEN", "no va",
                  "Post 2", "TEXTO DEL POST", "Hello", "VERSIÓN EN CASTELLANO", "Buenas"]
        xml = ('<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
               + "".join(f"<w:p><w:r><w:t>{x}</w:t></w:r></w:p>" for x in lineas) + "</w:body></w:document>")
        with tempfile.TemporaryDirectory() as t:
            ruta = Path(t) / "guia.docx"
            with zipfile.ZipFile(ruta, "w") as z:
                z.writestr("word/document.xml", xml)
            c = contenido.extraer_captions(contenido.parrafos_docx(ruta))
        self.assertEqual(c, {1: "Hola\n#A", 2: "Buenas"})

    def test_limite_de_menciones_no_cuenta_correos(self):
        self.assertEqual(contenido.problemas_caption("yo@ejemplo.com " * 21), [])
        self.assertEqual(len(contenido.problemas_caption("@ana " * 21)), 1)


if __name__ == "__main__":
    unittest.main()
