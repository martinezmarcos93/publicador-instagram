"""Línea de comandos del publicador. Ver 'publicador --help'."""
import argparse
import datetime
import getpass
import logging
import shutil
import sys
from pathlib import Path

from . import config as cfg
from . import contenido, medios, registro
from .calendario import Calendario
from .cliente import MAX_CARRUSEL, ClienteInstagram, ErrorApi, ErrorRed
from .publicar import ErrorPublicacion, Publicador
from .tunel import ErrorTunel, proveedor_urls

logger = logging.getLogger("publicador.cli")


def _titulo(caption: str) -> str:
    primera = caption.split("\n", 1)[0]
    return primera if len(primera) <= 70 else primera[:67] + "..."


def cmd_configurar(args, c, cal):
    print("Pegá el token generado en el panel de Meta (no se muestra al escribirlo).")
    token = getpass.getpass("Token: ").strip()
    if not token:
        raise cfg.ErrorConfig("No ingresaste ningún token")
    perfil = ClienteInstagram("me", token, c.version, c.host).perfil()   # si no sirve, no se guarda
    cfg.guardar_variables(c.ruta_env, {"IG_USER_ID": perfil["user_id"], "IG_ACCESS_TOKEN": token})
    print(f"Conectado a @{perfil.get('username')}. Datos guardados en {c.ruta_env}")


def cmd_crear(args, c, cal):
    origenes = [Path(i) for i in args.imagenes]
    faltan = [str(i) for i in origenes if not i.is_file()]
    if faltan:
        raise FileNotFoundError(f"No encuentro: {', '.join(faltan)}")
    if len(origenes) > MAX_CARRUSEL:
        raise ValueError(f"Un carrusel admite hasta {MAX_CARRUSEL} imágenes")
    texto = Path(args.texto).read_text(encoding="utf-8").strip()
    numero = args.id if args.id is not None else max((p["id"] for p in cal.listar()), default=0) + 1
    if numero < 1:
        raise ValueError("El número de post tiene que ser 1 o más")
    if cal.existe(numero):
        raise ValueError(f"Ya existe el post {numero}")
    ruta = c.dir_contenido / "posts" / f"{numero:02d}" / "caption.txt"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    c.dir_origen.mkdir(parents=True, exist_ok=True)
    nombres = []
    for i, origen in enumerate(origenes):
        nombre = f"{numero:02d}-{chr(ord('A') + i)}-{origen.name}"
        shutil.copyfile(origen, c.dir_origen / nombre)
        nombres.append(nombre)
    ruta.write_text(texto + "\n", encoding="utf-8")
    post = cal.crear({"id": numero, "titulo": _titulo(texto), "imagenes": nombres,
                      "caption": ruta.relative_to(c.dir_contenido).as_posix()})
    problemas = [x for r in medios.preparar_post(post, c.dir_origen, c.dir_media) for x in medios.validar_jpeg(r)]
    problemas += contenido.problemas_caption(contenido.construir_caption(texto, c.cta))
    print(f"Post {numero} creado con {len(nombres)} imagen(es). Texto editable en {ruta}")
    if problemas:
        print("Falta corregir antes de publicar:\n- " + "\n- ".join(problemas))


def cmd_eliminar(args, c, cal):
    cal.eliminar(args.post)
    print(f"Post {args.post} quitado del calendario (no se borra de Instagram ni se tocan los archivos)")


def cmd_marcar(args, c, cal):
    cambios = {"estado": args.estado, "notas": "Marcado a mano"}
    if args.estado == "pendiente":
        cambios.update(contenedor_id=None, media_id=None, publicado_en=None)
    cal.actualizar(args.post, cambios)
    print(f"Post {args.post}: {args.estado}")


def cmd_importar(args, c, cal):
    docx = Path(args.guia) if args.guia else c.dir_origen / "guia-textos.docx"
    captions = contenido.extraer_captions(contenido.parrafos_docx(docx))
    imagenes = contenido.agrupar_imagenes(c.dir_origen)
    for numero in sorted(captions):
        if numero in args.excluir:
            print(f"Post {numero}: excluido, se omite")
            continue
        ruta = c.dir_contenido / "posts" / f"{numero:02d}" / "caption.txt"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(captions[numero] + "\n", encoding="utf-8")
        datos = {"titulo": _titulo(captions[numero]), "caption": ruta.relative_to(c.dir_contenido).as_posix(),
                 "imagenes": imagenes.get(numero, [])}
        if cal.existe(numero):
            cal.actualizar(numero, datos)
        else:
            cal.crear({"id": numero, **datos})
    print(f"Calendario: {len(cal.listar())} posts en {c.ruta_calendario}")


def cmd_preparar(args, c, cal):
    posts = [cal.obtener(args.post)] if args.post else [p for p in cal.listar() if p["imagenes"]]
    for post in posts:
        rutas = medios.preparar_post(post, c.dir_origen, c.dir_media)
        problemas = [x for r in rutas for x in medios.validar_jpeg(r)]
        print(f"Post {post['id']:>2}: {len(rutas)} JPEG" + (f"  PROBLEMAS: {problemas}" if problemas else "  ok"))


def cmd_estado(args, c, cal):
    for p in cal.listar():
        marca = {"publicado": "✔", "incierto": "?", "publicando": "?"}.get(p["estado"], " ")
        formato = "carrusel" if len(p["imagenes"]) > 1 else ("imagen" if p["imagenes"] else "sin imagen")
        extra = f"  {p['notas']}" if p["notas"] else ""
        print(f"{marca} {p['id']:>2}  {p['estado']:<18} {formato:<10} {p['titulo']}{extra}")


def _cliente(c):
    c.exigir_credenciales()
    return ClienteInstagram(c.ig_user_id, c.token, c.version, c.host)


def cmd_conexion(args, c, cal):
    if not c.token:
        raise cfg.ErrorConfig(f"Falta IG_ACCESS_TOKEN en {c.ruta_env}")
    # IG_USER_ID se descubre con este comando; mientras falta se usa el alias "me"
    cliente = ClienteInstagram(c.ig_user_id or "me", c.token, c.version, c.host)
    perfil = cliente.perfil()
    print(f"Cuenta: @{perfil.get('username')}  tipo: {perfil.get('account_type')}  id: {perfil.get('user_id')}")
    if not c.ig_user_id:
        print(f"Guardá IG_USER_ID={perfil.get('user_id')} en {c.ruta_env}")
    if str(perfil.get("account_type")).upper() not in ("BUSINESS", "MEDIA_CREATOR"):
        print("ATENCIÓN: la API solo publica en cuentas Profesionales (Business o Creator)")
    print("Cupo de publicación:", cliente.limite_publicacion())


def cmd_publicar(args, c, cal):
    post = cal.obtener(args.post)
    pub = Publicador(c, ClienteInstagram(c.ig_user_id, c.token, c.version, c.host), cal)
    problemas = pub.revisar(post)
    print(f"\n=== Post {post['id']}: {post['titulo']} ===")
    print(f"Imágenes ({len(post['imagenes'])}): " + ", ".join(post["imagenes"]))
    print("\n--- Caption ---\n" + pub.caption_final(post) + "\n---------------")
    if problemas:
        print("\nNO SE PUEDE PUBLICAR:\n- " + "\n- ".join(problemas))
        return 1
    if not args.confirmar:
        print("\nSimulacro: no se publicó nada. Agregá --confirmar para publicar de verdad.")
        return 0
    c.exigir_credenciales()
    if input("\nEscribí PUBLICAR para publicar en Instagram: ").strip() != "PUBLICAR":
        print("Cancelado.")
        return 1
    media_id = pub.publicar(args.post, proveedor_urls(c))
    print(f"Publicado. media_id={media_id}")
    return 0


def cmd_refrescar(args, c, cal):
    nuevo, segundos = _cliente(c).refrescar_token()
    vence = (datetime.datetime.now() + datetime.timedelta(seconds=segundos)).date().isoformat()
    cfg.guardar_variables(c.ruta_env, {"IG_ACCESS_TOKEN": nuevo, "IG_TOKEN_VENCE": vence})
    print(f"Token renovado. Vence el {vence}. Guardado en {c.ruta_env}")


def main(argv=None) -> int:
    for salida in (sys.stdout, sys.stderr):   # consolas de Windows que no usan UTF-8
        if hasattr(salida, "reconfigure"):
            salida.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="publicador", description="Publica en Instagram con la API oficial de Meta")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("configurar", help="Pide el token, lo prueba y lo guarda fuera del proyecto")
    s = sub.add_parser("crear", help="Agrega un post a partir de un texto y sus imágenes")
    s.add_argument("--texto", required=True, help="archivo .txt (UTF-8) con el texto del post")
    s.add_argument("--imagenes", required=True, nargs="+", help="una imagen, o varias en orden para un carrusel")
    s.add_argument("--id", type=int, help="número de post (por defecto, el siguiente)")
    s = sub.add_parser("eliminar", help="Quita un post del calendario")
    s.add_argument("post", type=int)
    s = sub.add_parser("marcar", help="Corrige a mano el estado, después de mirar el perfil")
    s.add_argument("post", type=int)
    s.add_argument("estado", choices=("pendiente", "publicado"))
    s = sub.add_parser("importar", help="Carga muchos posts desde un .docx (formato en docs/importar-docx.md)")
    s.add_argument("--guia", help="por defecto, data/origen/guia-textos.docx")
    s.add_argument("--excluir", type=int, nargs="*", default=[], metavar="N", help="números de post a omitir")
    s = sub.add_parser("preparar", help="Convierte las imágenes a JPEG y las valida")
    s.add_argument("--post", type=int)
    sub.add_parser("estado", help="Lista el calendario")
    sub.add_parser("conexion", help="Prueba el token y muestra la cuenta")
    s = sub.add_parser("publicar", help="Simulacro por defecto; --confirmar para publicar")
    s.add_argument("post", type=int)
    s.add_argument("--confirmar", action="store_true")
    sub.add_parser("refrescar-token", help="Renueva el token por 60 días más")
    args = p.parse_args(argv)

    c = cfg.cargar()
    registro.configurar(c.dir_logs)
    cal = Calendario(c.ruta_calendario)
    comandos = {"configurar": cmd_configurar, "crear": cmd_crear, "eliminar": cmd_eliminar, "marcar": cmd_marcar,
                "importar": cmd_importar, "preparar": cmd_preparar, "estado": cmd_estado,
                "conexion": cmd_conexion, "publicar": cmd_publicar, "refrescar-token": cmd_refrescar}
    try:
        return comandos[args.cmd](args, c, cal) or 0
    except (cfg.ErrorConfig, ErrorPublicacion, ErrorApi, ErrorRed, ErrorTunel, KeyError, ValueError, OSError) as e:
        logger.error("%s: %s", args.cmd, e, exc_info=True)
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
