# Privacidad y seguridad

Esta página explica qué datos mueve el chat cuando lo pones en tu web. Te sirve para
responder a quien pregunte y para completar, si hace falta, la política de privacidad
de tu sitio.

## Resumen

- El chat **no pone cookies** en el navegador de quien lo usa.
- **No hay seguimiento** ni herramientas de analítica o publicidad dentro del chat.
- La conversación se guarda **solo en la pestaña del navegador** y se borra al cerrarla.
- **Solo texto:** no se suben archivos ni imágenes.
- El chat solo se muestra en los **dominios que el administrador ha permitido**.

## Qué se envía y a dónde

Cuando alguien usa el chat, su navegador se conecta **solo con el servidor del
asistente** (la dirección que aparece en el `src` del script). No se conecta con
otros servicios, salvo para cargar el logo si el administrador ha puesto uno.

Se envía:

| Dato | Para qué |
|---|---|
| La pregunta y los mensajes anteriores de esa conversación (como mucho los 20 últimos, de hasta 4000 caracteres cada uno) | Para que el asistente responda teniendo en cuenta lo que ya se habló. |
| La clave del sitio (`pk_...`) | Para saber desde qué web se pregunta y aplicar su configuración. No es secreta. |
| La dirección IP y los datos técnicos que envía cualquier navegador | La IP se usa para los límites de preguntas por minuto (ver abajo). |

Después, el **servidor** del asistente busca la respuesta en su fondo documental y la
redacta con un modelo de lenguaje. Según cómo lo haya configurado el administrador:

- El modelo puede funcionar **en el propio servidor** o ser un **servicio externo**
  (por ejemplo Gemini, de Google). En el segundo caso, la pregunta llega a ese servicio.
- Si la **búsqueda en internet** está permitida para tu sitio, la pregunta puede usarse
  para buscar en internet cuando los documentos no bastan.

Si necesitas saber exactamente qué servicios se usan y qué se guarda en los registros
técnicos del servidor, pregúntalo al administrador del asistente.

> **Recomendación:** avisa a quien use el chat de que **no escriba datos personales**
> (nombre completo, DNI, salud...). El asistente no los necesita para responder.

## Qué se guarda en el navegador

- La conversación se guarda en el **almacenamiento de sesión** (`sessionStorage`) del
  navegador. Así no se pierde al cambiar de página dentro de tu web.
- Se guarda dentro del espacio del servidor del asistente, **no** en el de tu web: tu
  página no puede leerla.
- Se borra sola al **cerrar la pestaña**. Se guardan como máximo los 60 últimos mensajes.
- **No se usan cookies** ni almacenamiento permanente (`localStorage`).

## Qué no hace el chat

- No usa cookies, píxeles de seguimiento ni analítica.
- No carga tipografías ni scripts de otros servidores: todo viene del servidor del
  asistente.
- No lee el contenido de tu página. El chat vive en un marco aislado (`iframe`) y tu
  página tampoco puede leer lo que pasa dentro.
- No genera imágenes ni acepta archivos: en esta versión es **solo texto**.

¿Necesitas un aviso de cookies para el chat? El chat no instala cookies. Revisa tu
caso con quien lleve la protección de datos de tu institución, sobre todo si el
servidor usa un modelo externo.

## Cómo se protege

- **Dominios permitidos.** El administrador indica en qué webs se puede mostrar el
  chat. En cualquier otra web, el navegador se niega a mostrarlo.
- **La clave no es secreta.** Cualquiera puede verla en el código de tu página, y no pasa
  nada: por sí sola no sirve en otra web, porque esa web no está entre los dominios
  permitidos.
- **Sesiones que caducan.** Cada conversación usa un permiso temporal del servidor que
  dura 30 minutos y se renueva solo.
- **Desactivar o cambiar la clave.** Si hiciera falta, el administrador puede desactivar
  tu sitio o generar una clave nueva. Con una clave nueva, hay que actualizar la línea
  del script en tu página.

## Límites de preguntas

Para que nadie sature el servicio, hay límites por persona (por dirección IP):

| Límite | Valor por defecto |
|---|---|
| Preguntas por minuto, en cada sitio | 20. El administrador puede cambiarlo entre 1 y 120. |
| Aperturas del chat por minuto, en todo el servidor | 60. |

Si alguien supera el límite, el chat le avisa: «Has enviado muchas preguntas
seguidas. Podrás preguntar de nuevo en N s.» Cuando pasa ese tiempo, puede seguir.
Ver [Problemas frecuentes](problemas-frecuentes.md#has-enviado-muchas-preguntas-seguidas).

Las personas que comparten conexión (por ejemplo, un aula o la wifi de un museo) pueden
compartir la misma IP y, por tanto, el límite. Si es tu caso, pide al administrador que
lo suba.
