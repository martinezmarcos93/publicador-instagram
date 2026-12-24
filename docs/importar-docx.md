# Importar posts desde un .docx

Útil si escribís muchos posts en un solo documento de Word o Google Docs. Cada uno de estos títulos va en un párrafo propio:

```
Post 1
TEXTO DEL POST
Acá va el texto, en los párrafos que quieras.
#Hashtags

Post 2
TEXTO DEL POST
Text in another language.
VERSIÓN EN CASTELLANO
Si existe esta sección, se usa en lugar de la anterior.
PROMPT PARA LA IMAGEN
Desde acá se ignora.
```

También cortan el texto las secciones que empiezan con `TEXTOS DE LAS LÁMINAS` y `REVISAR ANTES`.

Las imágenes van en `data/origen/` y se asignan por el nombre: `01-foto.png` es el post 1; `02-A-tapa.png` y `02-B-cierre.png` son el carrusel del post 2.

```bash
publicador importar --guia mis-posts.docx
publicador importar --guia mis-posts.docx --excluir 4 7
publicador preparar
```

Volver a importar pisa los textos con los del documento, pero conserva el estado de cada post.
