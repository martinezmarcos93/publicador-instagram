"""Carga de configuración: .env fuera del proyecto + variables de entorno."""
import os
import stat
from dataclasses import dataclass
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
ENV_POR_DEFECTO = Path.home() / ".config" / "publicador-instagram" / ".env"


class ErrorConfig(Exception):
    pass


def leer_env(ruta: Path) -> dict:
    valores = {}
    if not ruta.exists():
        return valores
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        valores[clave.strip()] = valor.strip().strip('"').strip("'")
    return valores


def guardar_variables(ruta: Path, nuevas: dict) -> None:
    """Actualiza claves del .env de forma atómica y con permisos 600."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    lineas = ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []
    pendientes = dict(nuevas)
    salida = []
    for linea in lineas:
        clave = linea.partition("=")[0].strip()
        if clave in pendientes:
            salida.append(f"{clave}={pendientes.pop(clave)}")
        else:
            salida.append(linea)
    salida.extend(f"{k}={v}" for k, v in pendientes.items())
    tmp = ruta.with_name(ruta.name + ".tmp")
    tmp.write_text("\n".join(salida) + "\n", encoding="utf-8")
    os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    os.replace(tmp, ruta)


@dataclass(frozen=True)
class Config:
    ig_user_id: str
    token: str
    version: str
    host: str
    media_base_url: str
    cta: str
    ruta_env: Path
    raiz: Path

    @property
    def dir_contenido(self) -> Path:
        return self.raiz / "contenido"

    @property
    def dir_origen(self) -> Path:
        return self.raiz / "data" / "origen"

    @property
    def dir_media(self) -> Path:
        return self.raiz / "data" / "media"

    @property
    def dir_logs(self) -> Path:
        return self.raiz / "logs"

    @property
    def ruta_calendario(self) -> Path:
        return self.dir_contenido / "calendario.json"

    def exigir_credenciales(self) -> None:
        faltan = [n for n, v in (("IG_USER_ID", self.ig_user_id), ("IG_ACCESS_TOKEN", self.token)) if not v]
        if faltan:
            raise ErrorConfig(f"Faltan {', '.join(faltan)} en {self.ruta_env}")


def cargar(raiz: Path = RAIZ, entorno=None, ruta_env: Path = None) -> Config:
    entorno = os.environ if entorno is None else entorno
    ruta_env = Path(ruta_env or entorno.get("PUBLICADOR_ENV") or ENV_POR_DEFECTO)
    valores = {**leer_env(ruta_env), **{k: v for k, v in entorno.items() if k.startswith(("IG_", "MEDIA_", "CTA_"))}}
    return Config(
        ig_user_id=valores.get("IG_USER_ID", ""),
        token=valores.get("IG_ACCESS_TOKEN", ""),
        version=valores.get("IG_API_VERSION", "v27.0"),
        host=valores.get("IG_HOST", "graph.instagram.com"),
        media_base_url=valores.get("MEDIA_BASE_URL", "").rstrip("/"),
        cta=valores.get("CTA_TEXTO", ""),
        ruta_env=ruta_env,
        raiz=Path(raiz),
    )
