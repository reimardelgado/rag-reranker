# Controlar el chat con JavaScript

Cuando el chat está instalado, tu página tiene un objeto llamado
`window.AsistenteIbero` con cuatro funciones. Sirven, por ejemplo, para abrir el chat
desde un botón o un enlace tuyo.

| Función | Qué hace |
|---|---|
| `window.AsistenteIbero.open()` | Abre el chat. |
| `window.AsistenteIbero.close()` | Cierra el chat. |
| `window.AsistenteIbero.toggle()` | Lo abre si está cerrado y lo cierra si está abierto. |
| `window.AsistenteIbero.mount()` | Busca en la página chats nuevos y los monta (para aplicaciones de una sola página, ver [abajo](#volver-a-montar-el-chat-en-aplicaciones-de-una-sola-página)). |

> **JavaScript** es el lenguaje que hace que una página reaccione a lo que haces (pulsar
> un botón, por ejemplo). No necesitas saber programar para copiar estos ejemplos.

## Abrir el chat desde tu propio botón

1. Instala el chat en forma de **burbuja** (ver [Instalación en HTML](instalacion-html.md#forma-1-burbuja-flotante)).
2. Pega este botón donde quieras que aparezca:

   ```html
   <button type="button" onclick="window.AsistenteIbero && window.AsistenteIbero.open()">
     Pregunta al asistente
   </button>
   ```

3. Guarda y recarga la página.

**Qué vas a ver:** al pulsar tu botón, se abre el panel del chat, igual que si pulsaras
el botón redondo.

La parte `window.AsistenteIbero &&` evita un error si alguien pulsa el botón antes de
que el chat termine de cargar: en ese caso, simplemente no pasa nada.

## Un enlace en el texto

```html
<p>¿Tienes dudas sobre los íberos?
  <a href="#" onclick="window.AsistenteIbero && window.AsistenteIbero.open(); return false;">Pregunta al asistente</a>.
</p>
```

**Qué vas a ver:** un enlace normal dentro del párrafo que abre el chat.

## Abrir y cerrar con el mismo botón

```html
<button type="button" onclick="window.AsistenteIbero && window.AsistenteIbero.toggle()">
  Mostrar u ocultar el asistente
</button>
```

## Desde tu propio archivo JavaScript

Si prefieres no poner código en el HTML:

```html
<button type="button" id="abrir-asistente">Pregunta al asistente</button>
<script>
  document.getElementById("abrir-asistente").addEventListener("click", function () {
    if (window.AsistenteIbero) window.AsistenteIbero.open();
  });
</script>
```

## Qué hace cada función según la forma del chat

| Forma | `open()` | `close()` | `toggle()` |
|---|---|---|---|
| Burbuja (`bubble`) | Abre el panel. | Cierra el panel. | Abre o cierra el panel. |
| Incrustado (`inline`) | Desplaza la página hasta el chat y pone el cursor en él. | No hace nada (el chat siempre está a la vista). | Igual que `open()`. |
| Página completa (`page`) | Desplaza la página hasta el chat y pone el cursor en él. Si se instaló sin hueco (solo el enlace), lleva al chat a pantalla completa (sale de tu página). | No hace nada. | Igual que `open()`. |

**Si tienes varias formas en la misma página** (por ejemplo una burbuja y un bloque
incrustado), las funciones controlan **la burbuja**. Si no hay burbuja, controlan el
primer bloque incrustado; si tampoco hay, la página completa.

Un chat cuyo hueco (o cuyo botón redondo) se ha **quitado de la página** se olvida
solo: las funciones pasan al siguiente chat que siga en la página, o no hacen nada si
no queda ninguno.

## Volver a montar el chat en aplicaciones de una sola página

En React, Vue, Angular y similares, la página no se recarga al cambiar de ruta: la
aplicación borra y vuelve a crear partes de la página. `window.AsistenteIbero.mount()`
revisa la página y monta lo que falte:

- cada `<script>` del chat añadido después de la carga, y
- cada hueco (`data-target`) que se haya vuelto a crear después de que la aplicación
  borrara el anterior.

Llamarla de más no duplica nada: un chat que ya está montado se deja como está. Por
ejemplo, después de que tu aplicación pinte la ruta que contiene el hueco:

```js
if (window.AsistenteIbero) window.AsistenteIbero.mount();
```

Si sigues la [guía de aplicaciones](instalacion-frameworks.md#aplicaciones-de-una-sola-página-react-vue-angular),
que añade el script al montar el componente, no necesitas llamarla: cada script nuevo
se monta solo.

## Cuándo está disponible

`window.AsistenteIbero` existe cuando el script del chat ha terminado de cargarse
(poco después de que se cargue tu página). Antes vale `undefined`; por eso los ejemplos
comprueban `window.AsistenteIbero &&` antes de llamar a la función.

Otras formas de cerrar el chat, sin JavaScript:

- El botón redondo (pulsado otra vez).
- La tecla `Esc`.
- El botón de cerrar de la cabecera del chat.
