# Controlar el chat con JavaScript

Cuando el chat está instalado, tu página tiene un objeto llamado
`window.AsistenteIbero` con tres funciones. Sirven, por ejemplo, para abrir el chat
desde un botón o un enlace tuyo.

| Función | Qué hace |
|---|---|
| `window.AsistenteIbero.open()` | Abre el chat. |
| `window.AsistenteIbero.close()` | Cierra el chat. |
| `window.AsistenteIbero.toggle()` | Lo abre si está cerrado y lo cierra si está abierto. |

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
| Página completa (`page`) | Lleva al chat a pantalla completa (sale de tu página). | No hace nada. | Igual que `open()`. |

**Si tienes varias formas en la misma página** (por ejemplo una burbuja y un bloque
incrustado), las funciones controlan **la burbuja**. Si no hay burbuja, controlan el
primer bloque incrustado; si tampoco hay, la página completa.

## Cuándo está disponible

`window.AsistenteIbero` existe cuando el script del chat ha terminado de cargarse
(poco después de que se cargue tu página). Antes vale `undefined`; por eso los ejemplos
comprueban `window.AsistenteIbero &&` antes de llamar a la función.

Otras formas de cerrar el chat, sin JavaScript:

- El botón redondo (pulsado otra vez).
- La tecla `Esc`.
- El botón de cerrar de la cabecera del chat.
