# Guía para poner el Asistente Íbero UJA en tu página web

El **Asistente Íbero UJA** es un chat que responde preguntas sobre arqueología íbera.
Sus respuestas se apoyan en los documentos del grupo de investigación de arqueología
de la Universidad de Jaén.

Esta guía es para quien quiere poner el chat en su página: el responsable de una web,
la persona que edita un gestor de contenidos (WordPress, Moodle...) o quien
desarrolla una aplicación. No hace falta saber programar para la instalación básica.

> **Palabras que vas a leer**
>
> - **Servidor del asistente:** el ordenador donde funciona el chat. Lo gestiona otra
>   persona, a la que llamamos **administrador**. En los ejemplos usamos la dirección
>   `https://chat.ejemplo.es`; tú usarás la que te dé el administrador.
> - **Clave del sitio:** un código que empieza por `pk_`. Identifica tu página. **No es
>   secreta**: se puede ver en el código de tu web y no pasa nada.
> - **Dominio permitido:** la dirección de tu web (por ejemplo `https://www.museo.es`).
>   El chat solo se muestra en las webs que el administrador ha permitido.
> - **Código para instalar:** unas pocas líneas de texto que copias y pegas en tu página.

## Instálalo en 5 minutos

### Paso 1. Pide dos cosas al administrador

Escribe al administrador del asistente y pídele:

1. **La clave de tu sitio** (empieza por `pk_`), o directamente el **código para
   instalar**. El panel de administración lo genera listo para copiar, en la sección
   **Instalación**.
2. Que **añada tu dominio** a la lista de dominios permitidos. Dale la dirección
   exacta de tu web, sin nada detrás del nombre. Por ejemplo `https://www.museo.es`.

Ten en cuenta:

- `https://www.museo.es` y `https://museo.es` son **dos dominios distintos**. Si tu
  web funciona con los dos, pide que añadan los dos.
- Si pruebas primero en una web de pruebas (por ejemplo `https://pruebas.museo.es`),
  pide que añadan también ese dominio.

**Qué vas a ver:** el administrador te envía una línea parecida a esta (con su
dirección y tu clave):

```html
<script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
```

### Paso 2. Pega la línea en tu página

1. Abre el código HTML de tu página (o el editor de tu gestor de contenidos).
2. Busca la etiqueta `</body>`, que está casi al final.
3. Pega la línea **justo antes** de `</body>`.
4. Guarda y publica la página.

Si usas WordPress, Moodle u otro gestor, sigue la guía de tu caso (abajo): allí se
explica dónde pegarla sin tocar código.

**Qué vas a ver:** tu página igual que antes. El chat aparece al cargarla en el navegador.

### Paso 3. Comprueba que funciona

1. Abre tu página en el navegador. Si ya estaba abierta, recárgala.
2. Mira la esquina inferior derecha.
3. Pulsa el botón redondo.
4. Escribe una pregunta, por ejemplo «¿Qué es un oppidum?», y pulsa **Enviar**.

**Qué vas a ver:**

- Un **botón redondo** con un bocadillo de chat en la esquina inferior derecha (o
  izquierda, si así lo configuró el administrador).
- Al pulsarlo, se abre un **panel** con el nombre del asistente, un saludo y un
  cuadro para escribir.
- Al enviar la pregunta, la respuesta **va apareciendo poco a poco**. Debajo puede
  aparecer la lista de **Fuentes** (los documentos de donde sale).

Si algo no aparece así, mira [Problemas frecuentes](problemas-frecuentes.md).

## Guías

| Si quieres... | Lee |
|---|---|
| Instalarlo en una web hecha a mano (HTML) y elegir cómo se ve (burbuja, bloque o página) | [Instalación en HTML](instalacion-html.md) |
| Instalarlo en WordPress | [Instalación en WordPress](instalacion-wordpress.md) |
| Instalarlo en React, Vue, Angular, Moodle u otro gestor | [Instalación en aplicaciones y otros gestores](instalacion-frameworks.md) |
| Cambiar colores, logo, nombre, saludo o tono | [Personalización](personalizacion.md) |
| Abrir el chat desde tu propio botón | [Controlar el chat con JavaScript](api-javascript.md) |
| Saber qué datos se envían | [Privacidad y seguridad](privacidad-y-seguridad.md) |
| Resolver un problema | [Problemas frecuentes](problemas-frecuentes.md) |

¿Eres quien instala y mantiene el servidor? Tu guía es
[Puesta en marcha del servidor](puesta-en-marcha.md).

## Lo que conviene saber antes de empezar

- **Solo texto.** En esta versión el chat responde con texto. No genera imágenes.
- **No rompe tu página.** El chat vive en un marco aislado (un `iframe`). Los
  estilos de tu web no lo deforman y los suyos no cambian tu web.
- **Funciona en móvil.** En pantallas pequeñas, el panel ocupa toda la pantalla.
- **Se puede usar con teclado y lector de pantalla.** La tecla `Esc` cierra el panel.
- **`https://` en los dos lados.** Si tu web usa `https://`, el servidor del asistente
  también debe usarlo (ver [Problemas frecuentes](problemas-frecuentes.md#la-web-usa-https-y-el-asistente-http)).
