# Instalación en una web HTML

Esta guía es para webs hechas con archivos HTML (o con una plantilla que puedes
editar). Si usas WordPress, mira [Instalación en WordPress](instalacion-wordpress.md).

En todos los ejemplos:

- `https://chat.ejemplo.es` es la dirección del servidor del asistente. Cámbiala por
  la que te dio el administrador.
- `pk_TU_CLAVE` es la clave de tu sitio. Cámbiala por la tuya.

Lo más fácil es copiar el código desde el panel de administración (sección
**Instalación**): ya lleva la dirección y la clave correctas. Si no tienes acceso al
panel, pídeselo al administrador.

> **Antes de empezar:** el administrador tiene que haber añadido tu dominio (por
> ejemplo `https://www.museo.es`) a los **dominios permitidos**. Si no, el chat no se
> mostrará. Ver [Instálalo en 5 minutos](README.md#instálalo-en-5-minutos).

## Elige cómo quieres verlo

El chat se puede mostrar de tres formas. Se elige con `data-mode`.

| Forma | `data-mode` | Cómo se ve | Úsalo cuando... |
|---|---|---|---|
| **Burbuja** | `bubble` | Un botón redondo en una esquina. Al pulsarlo se abre el chat encima de la página. | Quieres el chat disponible en toda la web sin ocupar sitio. |
| **Incrustado** | `inline` | El chat ocupa un bloque dentro de la página, como una imagen o un vídeo. | Tienes una página o una sección dedicada al asistente. |
| **Página completa** | `page` | El chat ocupa todo el alto de la ventana, dentro de tu página. | Quieres una página propia del asistente, por ejemplo `/asistente`. |

Puedes usar varias formas a la vez en la misma página, por ejemplo una burbuja y un
bloque incrustado.

## Forma 1: burbuja flotante

1. Abre el archivo HTML de tu página (o la plantilla común de tu web, para que salga
   en todas las páginas).
2. Busca `</body>`, casi al final del archivo.
3. Pega esta línea **justo antes** de `</body>`:

   ```html
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
   ```

4. Guarda el archivo y súbelo a tu web como haces siempre.

Así queda el final de tu archivo:

```html
    ...el contenido de tu página...
    <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
  </body>
</html>
```

**Qué vas a ver:** al abrir la página, un botón redondo en la esquina inferior
derecha. Al pulsarlo se abre el chat. Al pulsarlo otra vez, o con la tecla `Esc`, se
cierra.

> La esquina (derecha o izquierda) no se elige en el código: la elige el
> administrador en el panel. Ver [Personalización](personalizacion.md).

## Forma 2: chat incrustado en la página

Necesitas dos cosas: **un hueco** (un `div`) donde aparecerá el chat y **la línea del
script**, que dice en qué hueco ponerlo.

1. Pega este código en el lugar exacto de la página donde quieres el chat:

   ```html
   <div id="asistente-ibero" style="height: 600px"></div>
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="inline" data-target="#asistente-ibero" defer></script>
   ```

2. Guarda y publica.

**Qué vas a ver:** un recuadro de chat de 600 píxeles de alto, con el saludo y las
preguntas sugeridas, en el sitio donde pegaste el código.

### La altura del bloque

- **Con altura fija** (como el ejemplo, `height: 600px`): el chat ocupa exactamente esa
  altura. Recomendamos **al menos 500 píxeles**; con menos se ve apretado.
- **Sin altura** (`<div id="asistente-ibero"></div>`): el chat empieza con 600 píxeles y
  luego se ajusta solo a su contenido, entre 440 y 720 píxeles.

Para cambiar la altura, cambia el número de `height`. Por ejemplo `height: 700px`.

### `data-target`: dónde va el chat

`data-target` indica el hueco donde se pone el chat. Se escribe como un selector CSS:

- `#asistente-ibero` significa «el elemento con `id="asistente-ibero"`». Es lo más
  sencillo y lo recomendado.
- También vale una clase, por ejemplo `.zona-chat`. Si hay varios elementos con esa
  clase, se usa **el primero**.

Si cambias el `id` del `div`, cambia también `data-target`. Tienen que coincidir:

```html
<div id="chat-museo" style="height: 600px"></div>
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="inline" data-target="#chat-museo" defer></script>
```

Si `data-target` no encuentra el hueco, el chat incrustado no aparece (y la consola
del navegador muestra `[Asistente Íbero] no se encontró data-target`).

## Forma 3: página completa

Úsala en una página dedicada al asistente (por ejemplo `https://www.museo.es/asistente`).

1. Pega este código en esa página, donde quieras que empiece el chat:

   ```html
   <div id="asistente-ibero" style="min-height: 100vh"></div>
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="page" data-target="#asistente-ibero" defer></script>
   ```

2. Guarda y publica.

**Qué vas a ver:** el chat dentro de tu página, ocupando **todo el alto de la ventana**
(`100vh`) y todo el ancho del `div`. Tu cabecera y tu pie de página siguen en su sitio,
arriba y abajo del chat.

- Si el `div` no tiene altura, el chat le pone `min-height: 100vh`. Si le das una
  altura propia (por ejemplo `style="height: 800px"`), el chat la rellena entera.
- Si **no** pones `data-target` (o no encuentra el `div`), en su lugar aparece un
  enlace «Abrir Asistente Íbero UJA» justo después del `<script>`. Al pulsarlo, el
  navegador deja tu página y abre el chat a pantalla completa en el servidor del
  asistente. El enlace tiene la clase `asistente-ibero-link`, para darle estilo desde
  tu hoja de estilos. Cambia su texto con [`data-label`](#resumen-de-la-línea-del-script).

## Burbuja e incrustado a la vez

Puedes pegar las dos líneas en la misma página. Por ejemplo, la burbuja en toda la web
y un bloque grande en la página «Pregunta al asistente»:

```html
<div id="asistente-ibero" style="height: 640px"></div>
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="inline" data-target="#asistente-ibero" defer></script>
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
```

**Qué vas a ver:** el bloque de chat en la página y, además, el botón redondo en la
esquina.

## Resumen de la línea del script

| Parte | Obligatoria | Qué hace |
|---|---|---|
| `src="https://.../widget/v1/assets/widget.js"` | Sí | Carga el chat desde el servidor del asistente. |
| `data-site-key="pk_..."` | Sí | La clave de tu sitio. Sin ella, no aparece nada. |
| `data-mode="..."` | No | `bubble` (por defecto), `inline` o `page`. Cualquier otro valor se trata como `bubble`. |
| `data-target="#..."` | Con `inline` y `page`, sí | El hueco donde se pone el chat. Con `page` sin hueco, aparece un enlace en su lugar. Con `bubble` no se usa. |
| `data-label="..."` | No | Con `bubble`, el nombre que lee el lector de pantalla en el botón redondo (por defecto «Abrir chat de Asistente Íbero UJA»). Con `page` sin hueco, el texto del enlace (por defecto «Abrir Asistente Íbero UJA»). |
| `defer` | Recomendado | Carga el chat sin retrasar tu página. `async` también funciona. |

Escríbelo siempre como una etiqueta `<script ...></script>` normal en el HTML de la
página. No funciona si lo cargas como módulo (`type="module"`).
