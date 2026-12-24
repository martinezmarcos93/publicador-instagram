"""Cliente mínimo de la Instagram API (Instagram Login), solo biblioteca estándar."""
import http.client
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("publicador.cliente")

MAX_CARRUSEL = 20


class ErrorApi(Exception):
    """Respuesta de error de la API (la API contestó y rechazó el pedido)."""

    def __init__(self, mensaje, status=None, codigo=None, subcodigo=None):
        super().__init__(mensaje)
        self.status = status
        self.codigo = codigo
        self.subcodigo = subcodigo


class ErrorRed(Exception):
    """No se pudo completar el intercambio (timeout, corte). El resultado es INCIERTO."""


class ErrorContenedor(Exception):
    """El contenedor terminó en ERROR o EXPIRED."""


class ClienteInstagram:
    def __init__(self, ig_user_id, token, version="v27.0", host="graph.instagram.com",
                 abrir=urllib.request.urlopen, dormir=time.sleep, timeout=30):
        self.ig_user_id = ig_user_id
        self._token = token
        self.version = version
        self.host = host
        self._abrir = abrir
        self._dormir = dormir
        self.timeout = timeout

    # --- transporte -------------------------------------------------------
    def _url(self, ruta, consulta=None):
        url = f"https://{self.host}/{self.version}/{ruta.lstrip('/')}"
        return f"{url}?{urllib.parse.urlencode(consulta)}" if consulta else url

    def _pedir(self, metodo, ruta, cuerpo=None, consulta=None, url_completa=None):
        url = url_completa or self._url(ruta, consulta)
        datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
        req = urllib.request.Request(url, data=datos, method=metodo)
        req.add_header("Authorization", f"Bearer {self._token}")
        if datos is not None:
            req.add_header("Content-Type", "application/json")
        try:
            with self._abrir(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            raise self._error_api(e) from None
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:
            # ValueError: respondió algo que no es JSON; tampoco se sabe qué pasó
            raise ErrorRed(f"{metodo} {ruta}: {type(e).__name__}") from None

    @staticmethod
    def _error_api(e):
        try:
            info = json.loads(e.read().decode("utf-8")).get("error", {})
        except (ValueError, AttributeError):
            info = {}
        return ErrorApi(info.get("message", f"HTTP {e.code}"), status=e.code,
                        codigo=info.get("code"), subcodigo=info.get("error_subcode"))

    # --- cuenta -----------------------------------------------------------
    def perfil(self):
        r = self._pedir("GET", "me", consulta={"fields": "user_id,username,account_type"})
        # La documentación muestra la respuesta envuelta en "data"; se aceptan las dos formas
        return r["data"][0] if r.get("data") else r

    def limite_publicacion(self):
        return self._pedir("GET", f"{self.ig_user_id}/content_publishing_limit",
                           consulta={"fields": "quota_usage,config"})

    def refrescar_token(self):
        """Devuelve (token_nuevo, segundos_de_vida). Requiere token de >=24 h y no vencido."""
        url = "https://{}/refresh_access_token?{}".format(
            self.host, urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": self._token}))
        r = self._pedir("GET", "refresh_access_token", url_completa=url)
        return r["access_token"], int(r["expires_in"])

    # --- contenedores -----------------------------------------------------
    def crear_contenedor_imagen(self, image_url, caption=None, es_item_carrusel=False):
        cuerpo = {"image_url": image_url}
        if es_item_carrusel:
            cuerpo["is_carousel_item"] = True
        elif caption:
            cuerpo["caption"] = caption
        return self._pedir("POST", f"{self.ig_user_id}/media", cuerpo)["id"]

    def crear_contenedor_carrusel(self, ids_hijos, caption=None):
        if not 2 <= len(ids_hijos) <= MAX_CARRUSEL:
            raise ValueError(f"Un carrusel lleva entre 2 y {MAX_CARRUSEL} elementos, no {len(ids_hijos)}")
        cuerpo = {"media_type": "CAROUSEL", "children": ",".join(ids_hijos)}
        if caption:
            cuerpo["caption"] = caption
        return self._pedir("POST", f"{self.ig_user_id}/media", cuerpo)["id"]

    def estado_contenedor(self, contenedor_id):
        return self._pedir("GET", contenedor_id, consulta={"fields": "status_code"}).get("status_code")

    def esperar_contenedor(self, contenedor_id, intervalo=3, maximo=300):
        """Consulta hasta FINISHED. Ritmo creciente; la doc recomienda no más de 1 consulta/min y 5 min."""
        esperado = 0
        while True:
            estado = self.estado_contenedor(contenedor_id)
            if estado in ("FINISHED", "PUBLISHED"):
                return estado
            if estado in ("ERROR", "EXPIRED"):
                raise ErrorContenedor(f"Contenedor {contenedor_id} en estado {estado}")
            if esperado >= maximo:
                raise ErrorContenedor(f"Contenedor {contenedor_id} sigue en {estado} tras {maximo} s")
            logger.info("Contenedor %s en %s, espero %s s", contenedor_id, estado, intervalo)
            self._dormir(intervalo)
            esperado += intervalo
            intervalo = min(intervalo * 2, 60)

    def publicar(self, contenedor_id):
        """media_publish. Si lanza ErrorRed el resultado es incierto: NO reintentar a ciegas."""
        try:
            r = self._pedir("POST", f"{self.ig_user_id}/media_publish", {"creation_id": contenedor_id})
        except ErrorApi as e:
            if e.status and e.status >= 500:   # el servidor falló: pudo haber publicado igual
                raise ErrorRed(f"media_publish: HTTP {e.status}") from e
            raise
        if not r.get("id"):
            raise ErrorRed("media_publish: respuesta sin id")
        return r["id"]
