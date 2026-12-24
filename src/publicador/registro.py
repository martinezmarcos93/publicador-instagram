"""Logging central con rotación diaria. El token nunca se loguea."""
import logging
import re
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

_PATRON_TOKEN = re.compile(r"(access_token=|Bearer\s+)[^\s&\"']+")


class FiltroSecretos(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _PATRON_TOKEN.sub(r"\1***", str(record.msg))
        if record.args:
            record.args = tuple(_PATRON_TOKEN.sub(r"\1***", str(a)) if isinstance(a, str) else a for a in record.args)
        return True


def configurar(dir_logs: Path, nivel=logging.INFO) -> None:
    dir_logs.mkdir(parents=True, exist_ok=True)
    raiz = logging.getLogger("publicador")
    if raiz.handlers:
        return
    raiz.setLevel(nivel)
    formato = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    archivo = TimedRotatingFileHandler(dir_logs / "publicador.log", when="midnight", backupCount=30, encoding="utf-8")
    consola = logging.StreamHandler()
    consola.addFilter(lambda r: r.levelno < logging.ERROR)   # los errores los muestra la CLI, sin traceback
    for h in (archivo, consola):
        h.setFormatter(formato)
        h.addFilter(FiltroSecretos())
        raiz.addHandler(h)
