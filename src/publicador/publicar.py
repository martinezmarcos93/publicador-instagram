"""Flujo de publicación de un post. Nunca publica dos veces y nunca adivina en estado incierto."""
import datetime
import logging

from . import contenido, medios
from .cliente import MAX_CARRUSEL, ErrorApi, ErrorContenedor, ErrorRed

logger = logging.getLogger("publicador.publicar")


class ErrorPublicacion(Exception):
    pass


class Publicador:
    def __init__(self, config, cliente, calendario):
        self.config = config
        self.cliente = cliente
        self.calendario = calendario

    # --- preparación ------------------------------------------------------
    def caption_final(self, post: dict) -> str:
        ruta = self.config.dir_contenido / post["caption"]
        texto = ruta.read_text(encoding="utf-8").strip()
        return contenido.construir_caption(texto, self.config.cta)

    def rutas_jpeg(self, post: dict) -> list:
        return [self.config.dir_media / f"{post['id']:02d}" / f"{i:02d}.jpg"
                for i in range(1, len(post["imagenes"]) + 1)]

    def revisar(self, post: dict) -> list:
        """Lista de problemas que impiden publicar (vacía = lista para publicar)."""
        problemas = []
        if not post["imagenes"]:
            return ["El post no tiene imágenes asignadas"]
        if len(post["imagenes"]) > MAX_CARRUSEL:
            problemas.append(f"Más de {MAX_CARRUSEL} imágenes")
        try:
            problemas += contenido.problemas_caption(self.caption_final(post))
        except FileNotFoundError:
            problemas.append(f"Falta el archivo de caption {post['caption']}")
        for ruta in self.rutas_jpeg(post):
            if not ruta.exists():
                problemas.append(f"Falta {ruta.name}: correr 'preparar'")
            else:
                problemas += medios.validar_jpeg(ruta)
        return problemas

    # --- publicación ------------------------------------------------------
    def publicar(self, post_id: int, proveedor_urls) -> str:
        post = self.calendario.obtener(post_id)
        if post["estado"] == "publicado":
            raise ErrorPublicacion(f"El post {post_id} ya está publicado (media {post['media_id']})")
        if post["estado"] in ("incierto", "publicando"):
            self._resolver_incierto(post)
            post = self.calendario.obtener(post_id)
            if post["estado"] == "publicado":
                raise ErrorPublicacion(f"El post {post_id} sí se había publicado; estado corregido")
        problemas = self.revisar(post)
        if problemas:
            raise ErrorPublicacion("No se puede publicar:\n- " + "\n- ".join(problemas))
        self._avisar_cupo()
        contenedor = self._contenedor_vigente(post) or self._crear_contenedor(post, proveedor_urls)
        return self._publicar_contenedor(post_id, contenedor)

    def _avisar_cupo(self) -> None:
        try:
            logger.info("Cupo de publicación: %s", self.cliente.limite_publicacion())
        except (ErrorApi, ErrorRed) as e:
            logger.warning("No se pudo consultar el cupo de publicación: %s", e)

    def _contenedor_vigente(self, post: dict):
        """Contenedor reutilizable, o None si se puede crear otro sin riesgo de duplicar."""
        if post["estado"] != "contenedor_creado" or not post["contenedor_id"]:
            return None
        try:
            estado = self.cliente.estado_contenedor(post["contenedor_id"])
        except (ErrorApi, ErrorRed) as e:
            raise ErrorPublicacion(
                f"No pude verificar el contenedor anterior ({e}). No creo otro para no duplicar: probá más tarde o, "
                f"si confirmaste en el perfil que no se publicó, corré 'marcar {post['id']} pendiente'.") from e
        if estado == "FINISHED":
            return post["contenedor_id"]
        if estado in ("EXPIRED", "ERROR"):
            return None
        if estado == "PUBLISHED":
            self._corregir_publicado(post)
            raise ErrorPublicacion(f"El post {post['id']} sí se había publicado; estado corregido")
        raise ErrorPublicacion(f"El contenedor anterior sigue en {estado}: esperá unos minutos y reintentá")

    def _corregir_publicado(self, post: dict) -> None:
        self.calendario.actualizar(post["id"], {
            "estado": "publicado", "notas": "Verificado por el estado del contenedor"})
        logger.info("Post %s: el contenedor figura PUBLISHED, estado corregido", post["id"])

    def _crear_contenedor(self, post: dict, proveedor_urls) -> str:
        caption = self.caption_final(post)
        rutas = self.rutas_jpeg(post)
        try:
            with proveedor_urls(post, rutas) as urls:
                if len(urls) == 1:
                    contenedor = self.cliente.crear_contenedor_imagen(urls[0], caption)
                else:
                    hijos = []
                    for url in urls:
                        hijo = self.cliente.crear_contenedor_imagen(url, es_item_carrusel=True)
                        self.cliente.esperar_contenedor(hijo)
                        hijos.append(hijo)
                    contenedor = self.cliente.crear_contenedor_carrusel(hijos, caption)
                self.cliente.esperar_contenedor(contenedor)
        except ErrorContenedor as e:
            raise ErrorPublicacion(str(e)) from e
        self.calendario.actualizar(post["id"], {"estado": "contenedor_creado", "contenedor_id": contenedor})
        logger.info("Post %s: contenedor %s listo", post["id"], contenedor)
        return contenedor

    def _publicar_contenedor(self, post_id: int, contenedor: str) -> str:
        self.calendario.actualizar(post_id, {"estado": "publicando"})
        try:
            media_id = self.cliente.publicar(contenedor)
        except ErrorRed as e:
            self.calendario.actualizar(post_id, {"estado": "incierto", "notas": f"media_publish sin respuesta: {e}"})
            logger.error("Post %s: estado INCIERTO tras media_publish: %s", post_id, e, exc_info=True)
            raise ErrorPublicacion(
                "La API no respondió a media_publish: no sé si se publicó. "
                "Revisá el perfil. Si volvés a correr 'publicar', primero se consulta qué pasó.") from e
        except ErrorApi as e:
            self.calendario.actualizar(post_id, {"estado": "contenedor_creado", "notas": f"Rechazado: {e}"})
            logger.error("Post %s: la API rechazó media_publish: %s", post_id, e, exc_info=True)
            raise ErrorPublicacion(f"La API rechazó la publicación: {e}") from e
        ahora = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        self.calendario.actualizar(post_id, {"estado": "publicado", "media_id": media_id,
                                             "publicado_en": ahora, "notas": ""})
        logger.info("Post %s publicado: media %s", post_id, media_id)
        return media_id

    def _resolver_incierto(self, post: dict) -> None:
        """Pregunta a la API qué pasó con el contenedor antes de decidir nada."""
        if not post["contenedor_id"]:
            raise ErrorPublicacion("Estado incierto sin contenedor registrado: revisá el perfil a mano")
        try:
            estado = self.cliente.estado_contenedor(post["contenedor_id"])
        except (ErrorApi, ErrorRed) as e:
            raise ErrorPublicacion(f"No pude verificar el contenedor: {e}") from e
        if estado == "PUBLISHED":
            self._corregir_publicado(post)
        elif estado == "FINISHED":
            self.calendario.actualizar(post["id"], {"estado": "contenedor_creado", "notas": "Verificado: no se publicó"})
            logger.info("Post %s: el contenedor sigue FINISHED, no se había publicado", post["id"])
        elif estado == "EXPIRED":   # venció sin publicarse: se puede empezar de nuevo
            self.calendario.actualizar(post["id"], {"estado": "pendiente", "contenedor_id": None,
                                                    "notas": "Verificado: venció sin publicarse"})
        else:
            raise ErrorPublicacion(
                f"Contenedor en estado {estado}: no se puede resolver solo. Mirá el perfil y corré "
                f"'marcar {post['id']} publicado' o 'marcar {post['id']} pendiente'.")
