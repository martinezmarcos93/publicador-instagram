"""Hosting temporal de imágenes: servidor local + túnel Cloudflare, solo mientras se publica."""
import contextlib
import functools
import http.server
import logging
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

logger = logging.getLogger("publicador.tunel")

_RE_URL = re.compile(r"https://[a-z0-9-]+\.trycloudflare\.com")


class ErrorTunel(Exception):
    pass


class _Manejador(http.server.SimpleHTTPRequestHandler):
    """Sirve solo .jpg, sin listado de directorios y sin ruido en consola."""

    def list_directory(self, path):
        self.send_error(404)

    def do_GET(self):
        if not self.path.lower().endswith(".jpg"):
            self.send_error(404)
            return
        super().do_GET()

    def log_message(self, formato, *args):
        logger.info("media: " + formato, *args)


@contextlib.contextmanager
def servidor_local(directorio: Path):
    manejador = functools.partial(_Manejador, directory=str(directorio))
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manejador)
    hilo = threading.Thread(target=servidor.serve_forever, daemon=True)
    hilo.start()
    try:
        yield servidor.server_address[1]
    finally:
        servidor.shutdown()
        servidor.server_close()


@contextlib.contextmanager
def tunel_cloudflare(puerto: int, espera: int = 40):
    binario = shutil.which("cloudflared")
    if not binario:
        raise ErrorTunel("No está cloudflared en el PATH")
    proc = subprocess.Popen([binario, "tunnel", "--url", f"http://127.0.0.1:{puerto}", "--no-autoupdate"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8")
    encontrada = []

    def leer():
        for linea in proc.stderr:
            m = _RE_URL.search(linea)
            if m and not encontrada:
                encontrada.append(m.group(0))

    threading.Thread(target=leer, daemon=True).start()
    try:
        limite = time.monotonic() + espera
        while not encontrada and time.monotonic() < limite and proc.poll() is None:
            time.sleep(0.5)
        if not encontrada:
            raise ErrorTunel("cloudflared no devolvió una URL pública a tiempo")
        logger.info("Túnel abierto en %s", encontrada[0])
        yield encontrada[0]
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()


def verificar_url(url: str, intentos: int = 15, pausa: float = 2.0) -> None:
    """Confirma desde afuera que la imagen se sirve como JPEG (el DNS del túnel puede demorar)."""
    ultimo = "sin respuesta"
    for _ in range(intentos):
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                if r.headers.get_content_type() == "image/jpeg":
                    return
                ultimo = f"content-type {r.headers.get_content_type()}"
        except OSError as e:
            ultimo = type(e).__name__
        time.sleep(pausa)
    raise ErrorTunel(f"La URL pública no sirve la imagen ({ultimo}): {url}")


def proveedor_urls(config):
    """Devuelve una función post -> contexto que entrega las URLs públicas de las imágenes del post."""

    @contextlib.contextmanager
    def para_post(post, rutas):
        relativas = [r.relative_to(config.dir_media).as_posix() for r in rutas]
        if config.media_base_url:
            yield [f"{config.media_base_url}/{rel}" for rel in relativas]
            return
        with servidor_local(config.dir_media) as puerto, tunel_cloudflare(puerto) as base:
            urls = [f"{base}/{rel}" for rel in relativas]
            verificar_url(urls[0])
            yield urls

    return para_post
