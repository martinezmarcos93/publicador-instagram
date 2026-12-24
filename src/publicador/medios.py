"""Preparación de imágenes: PNG, JPG o WebP -> JPEG (único formato que acepta la API) y validación."""
import logging
from pathlib import Path

from PIL import Image, ImageOps

logger = logging.getLogger("publicador.medios")

ANCHO_MIN, ANCHO_MAX = 320, 1440
RATIO_MIN, RATIO_MAX = 0.8, 1.91   # 4:5 vertical hasta 1.91:1 horizontal
MAX_BYTES = 8 * 1024 * 1024


def convertir_a_jpeg(origen: Path, destino: Path, calidad: int = 92) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(origen) as im:
        im = ImageOps.exif_transpose(im)   # fotos de celular: respeta la rotación
        if im.has_transparency_data:       # sin esto, lo transparente queda negro
            rgba = im.convert("RGBA")
            im = Image.new("RGB", rgba.size, "white")
            im.paste(rgba, mask=rgba.getchannel("A"))
        im = im.convert("RGB")
        if im.width > ANCHO_MAX:
            im = im.resize((ANCHO_MAX, round(im.height * ANCHO_MAX / im.width)), Image.Resampling.LANCZOS)
        im.save(destino, "JPEG", quality=calidad, optimize=True)
    return destino


def validar_jpeg(ruta: Path) -> list:
    """Devuelve la lista de problemas (vacía si la imagen sirve para Instagram)."""
    problemas = []
    with Image.open(ruta) as im:
        ancho, alto = im.size
        formato = im.format
    if formato != "JPEG":
        problemas.append(f"{ruta.name}: formato {formato}, se exige JPEG")
    if not ANCHO_MIN <= ancho <= ANCHO_MAX:
        problemas.append(f"{ruta.name}: ancho {ancho}px fuera de {ANCHO_MIN}-{ANCHO_MAX}")
    ratio = ancho / alto
    if not RATIO_MIN - 0.001 <= ratio <= RATIO_MAX:
        problemas.append(f"{ruta.name}: proporción {ratio:.2f} fuera de {RATIO_MIN}-{RATIO_MAX}")
    if ruta.stat().st_size > MAX_BYTES:
        problemas.append(f"{ruta.name}: pesa más de 8 MB")
    return problemas


def preparar_post(post: dict, dir_origen: Path, dir_media: Path) -> list:
    """Convierte las imágenes del post a data/media/NN/01.jpg, 02.jpg... y devuelve las rutas."""
    salida = []
    for i, nombre in enumerate(post["imagenes"], start=1):
        origen = dir_origen / nombre
        if not origen.exists():
            raise FileNotFoundError(f"Falta la imagen {origen}")
        destino = dir_media / f"{post['id']:02d}" / f"{i:02d}.jpg"
        salida.append(convertir_a_jpeg(origen, destino))
    logger.info("Post %s: %d imagen(es) convertidas a JPEG", post["id"], len(salida))
    return salida
