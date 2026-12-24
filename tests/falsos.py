"""Dobles de prueba: un 'urlopen' guionado que registra los pedidos."""
import io
import json
import urllib.error


class Respuesta:
    def __init__(self, cuerpo):
        self._b = json.dumps(cuerpo).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class Abrir:
    """Cada respuesta guionada es un dict (OK), un int (HTTP de error) o una Exception."""

    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.pedidos = []

    def __call__(self, req, timeout=None):
        self.pedidos.append({"metodo": req.get_method(), "url": req.full_url,
                             "cuerpo": json.loads(req.data) if req.data else None,
                             "auth": req.get_header("Authorization")})
        r = self.respuestas.pop(0)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, tuple):
            codigo, cuerpo = r
            raise urllib.error.HTTPError(req.full_url, codigo, "err", {}, io.BytesIO(json.dumps(cuerpo).encode()))
        return Respuesta(r)
