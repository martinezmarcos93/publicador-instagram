"""Lectura de la guía de textos (.docx) y armado de captions."""
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MAX_CAPTION = 2200
MAX_HASHTAGS = 30
MAX_MENCIONES = 20
EXTENSIONES = (".png", ".jpg", ".jpeg", ".webp")

_RE_POST = re.compile(r"Post (\d+)")
_RE_MENCION = re.compile(r"(?<!\w)@\w")
_RE_IMAGEN = re.compile(r"^(\d{2})-(?:([A-Z])-)?")
_RE_MARCADOR = re.compile(r"\[(?:OPCIONAL, )?COMPLETAR[^\]]*\]")
_PARADAS = ("TEXTOS DE LAS LÁMINAS", "PROMPT PARA", "VERSIÓN EN CAST", "REVISAR ANTES")


def parrafos_docx(ruta: Path) -> list:
    with zipfile.ZipFile(ruta) as z:
        raiz = ET.fromstring(z.read("word/document.xml"))
    parrafos = []
    for p in raiz.iter(f"{NS}p"):
        texto = "".join(
            "\t" if n.tag == f"{NS}tab" else (n.text or "")
            for n in p.iter() if n.tag in (f"{NS}t", f"{NS}tab"))
        parrafos.append(texto)
    return parrafos


def extraer_captions(parrafos: list) -> dict:
    """{numero_de_post: caption en castellano}. Si el post tiene versión en castellano, se usa esa."""
    bloques, actual = {}, None
    for texto in parrafos:
        m = _RE_POST.fullmatch(texto.strip())
        if m:
            actual = int(m.group(1))
            bloques[actual] = []
        elif actual is not None:
            bloques[actual].append(texto)
    captions = {}
    for numero, lineas in bloques.items():
        original, castellano, destino = [], [], None
        for texto in lineas:
            t = texto.strip()
            if t.startswith("TEXTO DEL POST"):
                destino = original
            elif t.startswith("VERSIÓN EN CAST"):
                destino = castellano
            elif t.startswith(_PARADAS):
                destino = None
            elif destino is not None:
                destino.append(t)
        elegido = castellano or original
        if elegido:
            captions[numero] = "\n".join(elegido).strip()
    return captions


def agrupar_imagenes(dir_origen: Path) -> dict:
    """{numero_de_post: [archivos en orden de lámina]} según el prefijo NN- o NN-A-."""
    grupos = {}
    for f in sorted(dir_origen.iterdir()):
        m = _RE_IMAGEN.match(f.name) if f.suffix.lower() in EXTENSIONES else None
        if m:
            grupos.setdefault(int(m.group(1)), []).append((m.group(2) or "", f.name))
    return {n: [nombre for _, nombre in sorted(items)] for n, items in grupos.items()}


def construir_caption(texto: str, cta: str = "") -> str:
    """Agrega el llamado a la acción antes de la línea de hashtags final."""
    if not cta:
        return texto
    lineas = texto.rstrip().split("\n")
    if lineas and lineas[-1].lstrip().startswith("#"):
        return "\n".join(lineas[:-1]).rstrip() + f"\n\n{cta}\n\n{lineas[-1]}"
    return f"{texto.rstrip()}\n\n{cta}"


def marcadores_pendientes(texto: str) -> list:
    return _RE_MARCADOR.findall(texto)


def problemas_caption(texto: str) -> list:
    problemas = []
    if len(texto) > MAX_CAPTION:
        problemas.append(f"El caption tiene {len(texto)} caracteres (máximo {MAX_CAPTION})")
    if texto.count("#") > MAX_HASHTAGS:
        problemas.append(f"Más de {MAX_HASHTAGS} hashtags")
    if len(_RE_MENCION.findall(texto)) > MAX_MENCIONES:
        problemas.append(f"Más de {MAX_MENCIONES} menciones")
    for marcador in marcadores_pendientes(texto):
        problemas.append(f"Marcador sin completar: {marcador[:60]}")
    return problemas
