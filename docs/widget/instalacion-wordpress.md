# Instalación en WordPress

Puedes poner el chat en WordPress **sin tocar el código del tema**. Hay dos caminos:

| Quieres... | Usa |
|---|---|
| El chat en **una sola página** (burbuja o bloque incrustado) | [Un bloque «HTML personalizado»](#opción-a-un-bloque-html-personalizado-en-una-página) |
| La burbuja en **todas las páginas** de la web | [Un plugin de cabecera y pie](#opción-b-la-burbuja-en-toda-la-web-con-un-plugin) |

En los ejemplos, cambia `https://chat.ejemplo.es` por la dirección del servidor del
asistente y `pk_TU_CLAVE` por la clave de tu sitio. Lo más cómodo es copiar el código
desde el panel de administración (sección **Instalación**).

> **Antes de empezar**
>
> - El administrador del asistente tiene que haber añadido el dominio de tu web
>   WordPress (por ejemplo `https://www.museo.es`) a los **dominios permitidos**.
> - Necesitas entrar en WordPress como **Administrador** (o Editor en una instalación
>   normal). WordPress no deja guardar código `<script>` a otros perfiles y lo borra
>   al guardar.

## Opción A: un bloque «HTML personalizado» en una página

### Burbuja solo en esta página

1. En el escritorio de WordPress, abre la página donde quieres el chat
   (**Páginas → Todas las páginas → Editar**).
2. Pulsa el botón **+** («Añadir bloque»).
3. Escribe `HTML` en el buscador y elige **HTML personalizado**.
4. Pega dentro del bloque:

   ```html
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
   ```

5. Pulsa **Actualizar** (o **Publicar**).

**Qué vas a ver:** en el editor, el bloque solo muestra el código (es normal). Al ver la
página publicada, aparece el botón redondo en la esquina inferior.

### Chat incrustado dentro del contenido (modo Gutenberg en línea)

Así el chat ocupa un bloque dentro de la página, entre tus párrafos e imágenes.

1. Abre la página en el editor de bloques (Gutenberg).
2. Sitúate donde quieres el chat y añade un bloque **HTML personalizado**.
3. Pega dentro del bloque estas dos líneas:

   ```html
   <div id="asistente-ibero" style="height: 600px"></div>
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="inline" data-target="#asistente-ibero" defer></script>
   ```

4. Pulsa **Actualizar**.

**Qué vas a ver:** en la página publicada, un recuadro de chat de 600 píxeles de alto en
el lugar del bloque. Puedes pulsar **Vista previa** en el editor para comprobarlo antes
de publicar.

- Para hacerlo más alto o más bajo, cambia `600px`. No bajes de `500px` o se verá
  apretado.
- Si pones **dos** bloques de chat incrustado en la misma página, cada uno necesita su
  propio `id` (por ejemplo `asistente-ibero` y `asistente-ibero-2`) y su `data-target`
  igual a ese `id` con `#` delante.

## Opción B: la burbuja en toda la web con un plugin

Un plugin de «fragmentos de cabecera y pie» añade código a todas las páginas sin editar
el tema. Un ejemplo conocido y gratuito es **WPCode** (antes «Insert Headers and
Footers»). Cualquier plugin parecido sirve.

1. En el escritorio, ve a **Plugins → Añadir nuevo**.
2. Busca `WPCode`, pulsa **Instalar ahora** y luego **Activar**.
3. En el menú lateral aparece **Code Snippets** (o «Fragmentos de código»). Entra en
   **Header & Footer** («Cabecera y pie»).
4. Pega la línea en la casilla **Footer** («Pie de página»):

   ```html
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
   ```

5. Pulsa **Guardar cambios**.

**Qué vas a ver:** el botón redondo en la esquina de **todas** las páginas de tu web.

> Los nombres exactos de los menús cambian un poco según la versión del plugin y el
> idioma. Lo importante es pegar la línea en la zona de **pie de página** (footer) o, si
> no existe, en la de **cabecera** (header): también funciona porque lleva `defer`.

## Si usas un plugin de caché u optimización

Plugins como WP Rocket, Autoptimize, LiteSpeed Cache o similares pueden **juntar** o
**retrasar** los scripts para que la web cargue más rápido. Si después de instalarlo
el chat no aparece:

1. Abre los ajustes del plugin de optimización.
2. Busca la lista de exclusiones de JavaScript (suele llamarse «Excluir archivos JS»
   o «Excluded JavaScript Files»).
3. Añade `widget/v1/assets/widget.js`.
4. Guarda y **vacía la caché** del plugin.

El chat necesita cargarse desde su propia dirección: si el plugin lo copia dentro de
otro archivo, deja de saber a qué servidor conectarse.

## Comprobar que funciona

1. Abre tu web en una ventana privada del navegador (así no ves una versión guardada).
2. Busca el botón redondo o el bloque de chat.
3. Haz una pregunta, por ejemplo «¿Qué es un oppidum?».

**Qué vas a ver:** la respuesta aparece poco a poco y, según la configuración, con sus
fuentes debajo. Si no, mira [Problemas frecuentes](problemas-frecuentes.md).

Más detalles sobre las formas del chat y `data-target`:
[Instalación en una web HTML](instalacion-html.md).
