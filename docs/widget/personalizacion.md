# Personalización: colores, logo, nombre y tono

Todo lo que cambia el aspecto o el comportamiento del chat se decide en el **panel de
administración**, no en el código de tu página. La línea `<script>` que pegaste **no
cambia**: cuando el administrador guarda un cambio, tu página lo muestra la próxima vez
que alguien la abra o la recargue.

Si no tienes acceso al panel, envía al administrador lo que quieres cambiar. Esta página
te ayuda a pedirlo con precisión.

> Cada sitio tiene su propia configuración. Lo que no se cambia en un sitio toma el
> **valor general** que el administrador haya puesto para todos.

## Qué se puede cambiar

| En el panel | Qué cambia | Valores |
|---|---|---|
| **Apariencia → Estilo base** | El estilo visual completo: colores, tipografías y formas. | **Cerámica íbera** (por defecto), **Cuaderno de excavación** o **Lo habitual**. |
| **Apariencia → Colores** | Los 9 colores del chat (ver la tabla de abajo). | Colores en formato `#RRGGBB`. |
| **Apariencia → Textos → Nombre visible** | El nombre que se ve en la cabecera del chat. | De 1 a 60 caracteres. Por defecto «Asistente Íbero UJA». |
| **Apariencia → Textos → Saludo** | El primer mensaje que se ve al abrir el chat. | Hasta 300 caracteres. |
| **Apariencia → Textos → Tono** | Cómo trata el asistente a quien pregunta. | **Cercano (tú)** o **Formal (usted)**. |
| **Apariencia → Textos → Preguntas sugeridas** | Botones con preguntas que se pueden pulsar para empezar. | Hasta 4 preguntas de hasta 120 caracteres. |
| **Apariencia → Textos → URL del logo** | La imagen de la cabecera. Sin logo, se usa el sello del estilo. | Una dirección que empiece por `https://` (máximo 500 caracteres) o vacío. |
| **Apariencia → Textos → Posición de la burbuja** | La esquina del botón flotante. | **Abajo a la derecha** o **Abajo a la izquierda**. |
| **Funciones → Mostrar fuentes** | Cómo se ven los documentos de donde sale cada respuesta. | **Ocultas**, **En lista** o **Plegables** (se abren al pulsar «Fuentes»). |
| **Funciones → Búsqueda en internet** | Si el asistente puede buscar en internet cuando los documentos no bastan. | Activada o desactivada para este sitio. |
| **Funciones → Límite de preguntas** | Cuántas preguntas por minuto puede hacer cada persona. | De 1 a 120. Por defecto 20. |

Notas:

- **El tono** cambia el trato de las respuestas y de los textos del chat. Por ejemplo
  «Escribe tu pregunta…» con tú y «Escriba su pregunta…» con usted.
- **El logo** se carga desde la dirección que indiques. Usa una imagen cuadrada y
  pequeña (se muestra a 36 × 36 píxeles).
- **La búsqueda en internet** de un sitio solo puede **restringir**: si el administrador
  la tiene desactivada para todo el servidor, ningún sitio la usa. Las fuentes que
  vienen de internet llevan la etiqueta «Internet» y se avisa de que no están
  verificadas.
- **Cerámica íbera** y **Lo habitual** usan una burbuja redonda; **Cuaderno de
  excavación** la usa cuadrada.

## Los tres estilos

| Estilo | Cómo es |
|---|---|
| **Cerámica íbera** | Tonos tierra y vino, inspirados en la cerámica íbera pintada. Es el estilo por defecto. |
| **Cuaderno de excavación** | Papel, tinta oscura y un acento rosa intenso, como un cuaderno de campo con cinta. Esquinas rectas. |
| **Lo habitual** | Blanco, gris y azul. Neutro, como la mayoría de los chats. |

Al elegir un estilo, el chat toma sus nueve colores. Después puedes cambiar solo los
que quieras.

## Los 9 colores y dónde se ven

| En el panel | Nombre técnico | Dónde se ve |
|---|---|---|
| Principal | `primary` | El botón **Enviar**, los acentos y el **botón redondo flotante**. |
| Texto sobre principal | `on_primary` | El texto y los iconos que van encima del color principal (por ejemplo en **Enviar** y en el botón flotante). |
| Fondo de cabecera | `header_bg` | La franja superior del chat, donde va el nombre. |
| Texto de cabecera | `header_text` | El nombre y los textos de esa franja. |
| Fondo | `background` | El fondo general del panel de chat. |
| Superficie | `surface` | Las burbujas con las respuestas del asistente. |
| Texto | `text` | El texto general: respuestas, saludo, fuentes. |
| Burbuja del usuario | `user_bubble` | Las burbujas con las preguntas de quien escribe. |
| Texto del usuario | `user_text` | El texto dentro de esas burbujas. |

Colores de cada estilo, por si quieres partir de uno:

| Color | Cerámica íbera | Cuaderno de excavación | Lo habitual |
|---|---|---|---|
| Principal | `#6b2a1e` | `#ff4f8b` | `#2563eb` |
| Texto sobre principal | `#f2e6d6` | `#1e1712` | `#ffffff` |
| Fondo de cabecera | `#d9b48f` | `#3b2a1e` | `#2563eb` |
| Texto de cabecera | `#1e1712` | `#e6e0d3` | `#ffffff` |
| Fondo | `#f2e6d6` | `#e6e0d3` | `#ffffff` |
| Superficie | `#e7ccae` | `#efeadf` | `#f3f4f6` |
| Texto | `#1e1712` | `#1e1712` | `#111827` |
| Burbuja del usuario | `#6b2a1e` | `#3b2a1e` | `#2563eb` |
| Texto del usuario | `#f2e6d6` | `#e6e0d3` | `#ffffff` |

## Por qué el panel puede rechazar un color

El chat tiene que poder leerse bien, también por personas mayores o con poca visión.
Por eso el panel comprueba el **contraste** entre cada texto y su fondo. El contraste
mide cuánto se distingue un color de otro: `1:1` es el mismo color y `21:1` es negro
sobre blanco.

La norma de accesibilidad WCAG, nivel AA, pide **al menos 4,5:1** para el texto. El
panel lo comprueba en estos cinco pares:

| Texto | Sobre |
|---|---|
| Texto sobre principal | Principal |
| Texto de cabecera | Fondo de cabecera |
| Texto | Fondo |
| Texto | Superficie |
| Texto del usuario | Burbuja del usuario |

Si un par no llega, el panel marca esos colores y avisa. Si aun así pulsas **Guardar**,
el cambio **se rechaza y no se guarda nada**. Por ejemplo, con el estilo
**Lo habitual** y un principal azul claro `#7fb2ff`, el texto blanco del estilo encima
no se lee bien. El servidor responde:

```
Valor inválido para site.theme: el par on_primary/primary (#ffffff sobre #7fb2ff)
tiene un contraste de 2.16:1 y WCAG AA exige al menos 4.5:1
```

Cómo arreglarlo:

- **Si cambias un color de fondo a uno claro**, cambia también el texto que va encima a
  uno oscuro (y al revés). Por ejemplo, principal `#7fb2ff` con texto sobre principal
  `#0b1f3a`.
- Cambia los dos colores del par **a la vez**, antes de guardar.
- Un color se escribe siempre con `#` y seis cifras o letras de la `a` a la `f`:
  `#004b87`. No valen nombres (`azul`) ni la forma corta (`#04b`).

## Cómo adaptar el chat a los colores de tu institución

1. **Reúne los colores de tu marca.** Búscalos en el manual de identidad, o pídelos a
   comunicación. Necesitas como mínimo un color principal (el más reconocible) y uno
   oscuro para textos.
2. **Elige el estilo base más parecido.** Si tu web es sobria y clara, **Lo habitual**
   suele ser el mejor punto de partida.
3. **Cambia primero los colores grandes:** Principal, Fondo de cabecera y Burbuja del
   usuario, normalmente con tu color principal.
4. **Ajusta los textos que van encima:** Texto sobre principal, Texto de cabecera y Texto
   del usuario. Con un color de marca oscuro, usa blanco o casi blanco; con uno claro,
   un texto oscuro.
5. **Deja Fondo, Superficie y Texto** como en el estilo, o usa un blanco roto, un gris
   muy claro y un casi negro.
6. **Mira la vista previa del panel.** Si un par no llega al contraste, el panel lo dice.
7. **Guarda** y recarga tu página para verlo.

**Qué vas a ver:** el botón flotante, la cabecera y tus preguntas con el color de tu
institución, y las respuestas sobre un fondo claro y legible.

Ejemplo con un azul institucional, sobre el estilo **Lo habitual** (todos los pares
cumplen el contraste):

| Color | Valor |
|---|---|
| Principal | `#004b87` |
| Texto sobre principal | `#ffffff` |
| Fondo de cabecera | `#00213f` |
| Texto de cabecera | `#f5f5f5` |
| Fondo | `#ffffff` |
| Superficie | `#eef2f7` |
| Texto | `#1a1a1a` |
| Burbuja del usuario | `#004b87` |
| Texto del usuario | `#ffffff` |

Si cambias después de estilo base, **tus colores se mantienen** y el resto pasa a ser el
del estilo nuevo.

Para el detalle técnico (claves `site.theme`, `site.tone`...), ver
[docs/widget-api.md](../widget-api.md#configuración-por-sitio).
