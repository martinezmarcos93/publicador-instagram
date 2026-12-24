# Publicador de Instagram

Publica imágenes y carruseles en tu Instagram desde la terminal, con la **API oficial de Meta**. Muestra todo antes de publicar, pide confirmación escrita y está diseñado para no publicar dos veces el mismo post.

- Tus textos, imágenes y token quedan en tu máquina. No hay servidores propios ni servicios de terceros más allá de Meta y, durante la publicación, un túnel temporal de Cloudflare.
- Publica imágenes sueltas y carruseles de hasta 20. **No** publica reels, videos ni historias, y no programa publicaciones.

> **Estado:** los tests cubren el flujo completo con una API simulada, pero todavía no se hizo una publicación real. Empezá con un post de prueba que puedas borrar.

## Requisitos

- Python 3.10 o superior.
- [`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) en el PATH (no hace falta cuenta). Instagram descarga las imágenes desde una URL pública y esto la crea solo mientras se publica. Alternativa: `MEDIA_BASE_URL` (ver Configuración).
- Una cuenta de Instagram **profesional** (Empresa o Creador) y **pública**. Se cambia gratis desde la app de Instagram.

## Instalación

```bash
git clone https://github.com/martinezmarcos93/publicador-instagram.git
cd publicador-instagram
python3 -m venv .venv
source .venv/bin/activate      # en Windows: .venv\Scripts\activate
pip install -e .
```

El `-e` es necesario: los posts se guardan en la carpeta del proyecto. Cada vez que abras una terminal nueva, volvé a activar el entorno.

## Probarlo sin cuenta (2 minutos)

```bash
publicador crear --texto ejemplos/texto.txt --imagenes ejemplos/lamina-1.png ejemplos/lamina-2.png
publicador estado
publicador publicar 1          # simulacro: muestra todo y no publica nada
publicador eliminar 1
```

## Conectar tu Instagram (una sola vez)

Cada persona crea su propia app en Meta; no hay que compartir tokens.

1. En [developers.facebook.com/apps](https://developers.facebook.com/apps), **Create App** → caso de uso **Other** → tipo **Business** → nombre y correo.
2. En la lista de productos, **Instagram** → **Set up**.
3. En el menú izquierdo, **Instagram → API setup with Instagram login**. Agregá tu cuenta de Instagram y tocá **Generate token**. Los permisos necesarios son `instagram_business_basic` e `instagram_business_content_publish`.
4. Copiá el token y corré:

```bash
publicador configurar          # lo pide sin mostrarlo, lo prueba y lo guarda
publicador conexion            # muestra la cuenta conectada y el cupo diario
```

Según la documentación de Meta, para publicar en una cuenta propia alcanza con *Standard Access*, sin pasar por App Review. Los nombres de los menús pueden variar: la referencia es la [guía oficial](https://developers.facebook.com/docs/instagram-platform/create-an-instagram-app).

### El token vence a los 60 días

```bash
publicador refrescar-token     # 60 días más
```

Corrélo una vez por mes. Tiene que tener al menos 24 horas; si ya venció no se puede renovar y hay que generar otro (paso 3).

## Publicar

```bash
publicador crear --texto mi-texto.txt --imagenes foto.jpg
publicador publicar 1                # revisar
publicador publicar 1 --confirmar    # pide escribir PUBLICAR y publica
```

| Comando | Qué hace |
|---|---|
| `configurar` | Pide el token, lo prueba y lo guarda |
| `conexion` | Muestra la cuenta conectada y el cupo |
| `crear --texto T --imagenes A [B ...]` | Agrega un post; varias imágenes forman un carrusel, en ese orden |
| `estado` | Lista los posts y su estado |
| `publicar N [--confirmar]` | Simulacro, o publicación real con `--confirmar` |
| `preparar [--post N]` | Vuelve a convertir las imágenes si cambiaste los originales |
| `marcar N pendiente\|publicado` | Corrige el estado a mano después de mirar el perfil |
| `eliminar N` | Quita el post del calendario (no lo borra de Instagram) |
| `refrescar-token` | Renueva el token |
| `importar` | Carga muchos posts desde un `.docx` ([formato](docs/importar-docx.md)) |

El texto de un post ya creado se edita en `contenido/posts/NN/caption.txt`. Si contiene `[COMPLETAR: ...]`, no se publica hasta que lo completes.

**Imágenes:** acepta PNG, JPG y WebP, y las convierte a JPEG. La proporción tiene que estar entre 4:5 (vertical) y 1.91:1 (horizontal), con 320 px de ancho como mínimo. En un carrusel, Instagram recorta todas según la primera. **Texto:** hasta 2200 caracteres, 30 hashtags y 20 menciones.

## Configuración

Vive en `~/.config/publicador-instagram/.env`, fuera del proyecto para que el token no termine en git. Las opciones están en [`.env.example`](.env.example). Las más útiles:

- `CTA_TEXTO`: frase de cierre que se agrega a todos los posts, antes de los hashtags.
- `MEDIA_BASE_URL`: si servís la carpeta `data/media/` en una URL pública propia, se usa esa y no se abre el túnel.

## Si algo falla

| Mensaje | Qué hacer |
|---|---|
| `No está cloudflared en el PATH` | Instalalo y abrí una terminal nueva |
| `cloudflared no devolvió una URL pública a tiempo` | Reintentá; puede ser la red o un firewall |
| `La API no respondió a media_publish` | Mirá tu perfil. Si volvés a correr `publicar`, primero pregunta a Instagram qué pasó |
| `No pude verificar el contenedor` | Reintentá más tarde. Si ves en el perfil qué pasó, usá `marcar` |
| Error de token vencido o inválido | Generá otro y corré `publicador configurar` |

El detalle queda en `logs/publicador.log`, con el token oculto.

## Cómo evita duplicados

Publicar son dos pasos: crear un *contenedor* y publicarlo. El estado se guarda antes de cada paso. Si Instagram no responde, o responde con un error de servidor, el post queda `incierto` y nunca se reintenta a ciegas: primero se consulta el contenedor. Solo se crea otro si el anterior falló o venció sin publicarse.

## Desarrollo

```bash
python -m unittest discover -s tests -t .
```

Python con biblioteca estándar; la única dependencia es Pillow. El código está en `src/publicador/`: `cli` (comandos), `publicar` (flujo), `cliente` (API), `tunel` (URL temporal), `medios` (imágenes), `contenido` (textos) y `calendario` (estado en JSON).

## Licencia

[MIT](LICENSE)
