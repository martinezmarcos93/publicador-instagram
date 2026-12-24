"""Calendario de publicaciones en JSON (editable a mano). CRUD con la nomenclatura estándar."""
import json
import os
from pathlib import Path

ESTADOS = ("pendiente", "contenedor_creado", "publicando", "incierto", "publicado")


class Calendario:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)

    def _leer(self) -> list:
        if not self.ruta.exists():
            return []
        return json.loads(self.ruta.read_text(encoding="utf-8"))

    def _escribir(self, posts: list) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_name(self.ruta.name + ".tmp")
        tmp.write_text(json.dumps(posts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.ruta)

    def existe(self, post_id: int) -> bool:
        return any(p["id"] == post_id for p in self._leer())

    def listar(self, estado: str = None) -> list:
        posts = sorted(self._leer(), key=lambda p: p["id"])
        return [p for p in posts if estado is None or p["estado"] == estado]

    def obtener(self, post_id: int) -> dict:
        for p in self._leer():
            if p["id"] == post_id:
                return p
        raise KeyError(f"No existe el post {post_id}")

    def crear(self, post: dict) -> dict:
        if self.existe(post["id"]):
            raise ValueError(f"Ya existe el post {post['id']}")
        post = {"estado": "pendiente", "contenedor_id": None, "media_id": None,
                "publicado_en": None, "notas": "", **post}
        self._escribir(self._leer() + [post])
        return post

    def actualizar(self, post_id: int, cambios: dict) -> dict:
        if "estado" in cambios and cambios["estado"] not in ESTADOS:
            raise ValueError(f"Estado inválido: {cambios['estado']}")
        posts = self._leer()
        for p in posts:
            if p["id"] == post_id:
                p.update(cambios)
                self._escribir(posts)
                return p
        raise KeyError(f"No existe el post {post_id}")

    def eliminar(self, post_id: int) -> None:
        posts = self._leer()
        restantes = [p for p in posts if p["id"] != post_id]
        if len(restantes) == len(posts):
            raise KeyError(f"No existe el post {post_id}")
        self._escribir(restantes)
