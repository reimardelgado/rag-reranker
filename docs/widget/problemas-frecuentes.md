# Problemas frecuentes

Busca lo que ves en tu página y sigue los pasos. Si nada funciona, escribe al
administrador del asistente con: la dirección de tu página, lo que ves y, si puedes,
lo que dice la consola del navegador.

> **Cómo abrir la consola del navegador:** en tu página, pulsa `F12` (o `Ctrl+Mayús+I`;
> en Mac, `Cmd+Opción+I`) y elige la pestaña **Consola** (o **Console**). Ahí el
> navegador escribe los errores en rojo o amarillo. Recarga la página con la consola
> abierta para verlos.

## Índice

- [No aparece la burbuja ni el chat](#no-aparece-la-burbuja-ni-el-chat)
- [El chat se abre pero sale un error del navegador](#el-chat-se-abre-pero-sale-un-error-del-navegador)
- [«El asistente no está disponible en este sitio»](#el-asistente-no-está-disponible-en-este-sitio)
- [El chat muestra {"detail": "Not Found"}](#el-chat-muestra-detail-not-found)
- [«Has enviado muchas preguntas seguidas»](#has-enviado-muchas-preguntas-seguidas)
- [«Hay muchas solicitudes en este momento»](#hay-muchas-solicitudes-en-este-momento)
- [El chat incrustado se ve aplastado](#el-chat-incrustado-se-ve-aplastado)
- [En una aplicación (React, Vue, Angular) el chat no vuelve a aparecer](#en-una-aplicación-react-vue-angular-el-chat-no-vuelve-a-aparecer)
- [La web usa https y el asistente http](#la-web-usa-https-y-el-asistente-http)
- [La política de seguridad (CSP) de tu web bloquea el chat](#la-política-de-seguridad-csp-de-tu-web-bloquea-el-chat)
- [Otros mensajes del chat](#otros-mensajes-del-chat)

## No aparece la burbuja ni el chat

Comprueba, en este orden:

1. **¿Está la línea en la página publicada?** Abre tu página, pulsa el botón derecho
   del ratón y elige **Ver código fuente de la página**. Busca `widget.js` (con
   `Ctrl+F`). Si no está, la línea no se guardó: vuelve a pegarla. En WordPress y
   Moodle, el editor puede borrarla si no tienes permisos (ver
   [WordPress](instalacion-wordpress.md) y [Moodle](instalacion-frameworks.md#moodle)).
2. **¿Tiene la clave?** La línea necesita `data-site-key="pk_..."`. Sin ella, la consola
   muestra `[Asistente Íbero] falta data-site-key en la etiqueta <script>`.
3. **¿Es la forma incrustada?** Comprueba que el `div` existe y que `data-target` coincide
   con su `id` (con `#` delante). Si no, la consola muestra
   `[Asistente Íbero] no se encontró data-target #...`. Ver
   [data-target](instalacion-html.md#data-target-dónde-va-el-chat).
4. **¿Se carga el script?** En la consola, busca errores que mencionen `widget.js`:
   - `Mixed Content`: tu web usa `https` y la línea `http`. Ver
     [La web usa https y el asistente http](#la-web-usa-https-y-el-asistente-http).
   - `Content Security Policy` o `script-src`: tu web bloquea scripts de otros
     servidores. Ver [La política de seguridad (CSP)](#la-política-de-seguridad-csp-de-tu-web-bloquea-el-chat).
   - `404` o `ERR_...`: la dirección del `src` está mal escrita o el servidor del
     asistente no responde. Copia la dirección del `src` en el navegador: debe
     descargarse o mostrarse un archivo de código. Si sale «Not Found» o un error,
     avisa al administrador (el servidor puede estar parado o con el chat desactivado).
   - `ERR_BLOCKED_BY_CLIENT`: un bloqueador de anuncios del navegador lo bloquea.
     Prueba en una ventana privada sin extensiones.
5. **¿Usas un plugin de caché u optimización?** Excluye `widget.js` de la optimización y
   vacía la caché. Ver [WordPress](instalacion-wordpress.md#si-usas-un-plugin-de-caché-u-optimización).

## El chat se abre pero sale un error del navegador

Ves el botón redondo, pero al abrirlo (o en el bloque incrustado) aparece una página
gris del navegador con un mensaje como «**chat.ejemplo.es ha rechazado la conexión**»
o «Este contenido está bloqueado». En la consola aparece algo como:

```
Refused to frame 'https://chat.ejemplo.es/' because an ancestor violates the following
Content Security Policy directive: "frame-ancestors https://otra-web.es"
```

**Causa:** tu dominio **no está entre los dominios permitidos** de tu sitio.

**Solución:**

1. Mira la dirección exacta de tu web en la barra del navegador: el principio, hasta la
   primera `/` después del nombre. Por ejemplo `https://www.museo.es`.
2. Pide al administrador que la añada **tal cual** a los dominios permitidos de tu sitio.
   - `https://www.museo.es` y `https://museo.es` son distintos.
   - `http://` y `https://` son distintos.
   - Si usas un puerto (`:8080`), también cuenta.
3. Cuando te confirme el cambio, recarga tu página.

**Qué vas a ver:** el chat con su saludo dentro del panel o del bloque.

## «El asistente no está disponible en este sitio»

Dentro del panel, del bloque o de la página completa aparece una página con los
colores del asistente y el aviso «El asistente no está disponible en este sitio»,
seguido de «Si eres responsable de esta página, revisa la clave del sitio y los
dominios permitidos en el panel de administración.»

**Causa:** el servidor no acepta la clave de tu sitio. Puede ser que:

- la clave esté **mal copiada** (falta o sobra algún carácter);
- el administrador haya **generado una clave nueva** y la antigua ya no sirva;
- tu sitio esté **desactivado** en el panel.

Si el mensaje aparece **con la página ya abierta** (el chat funcionaba y de repente
sale), el administrador acaba de desactivar el sitio o de generar una clave nueva.

**Solución:**

1. Pide al administrador el código actual de tu sitio (sección **Instalación** del
   panel), sustituye la línea entera en tu página y recarga.
2. Si el sitio se desactivó a propósito (por mantenimiento, por ejemplo), espera a que
   el administrador lo vuelva a activar.

## El chat muestra {"detail": "Not Found"}

Dentro del panel o del bloque aparece solo el texto `{"detail":"Not Found"}`.

**Causa:** el chat está **apagado en el servidor** (el administrador no ha configurado
`WIDGET_SESSION_SECRET`, o la base de ajustes no está disponible). Con una clave
incorrecta verías, en cambio, «El asistente no está disponible en este sitio».

**Solución:** avisa al administrador; ver
[Puesta en marcha](puesta-en-marcha.md).

## «Has enviado muchas preguntas seguidas»

El chat muestra: «Has enviado muchas preguntas seguidas. Podrás preguntar de nuevo en
N s.» (con usted: «Ha enviado muchas preguntas seguidas...»).

**Causa:** se superó el límite de preguntas por minuto (por defecto, 20 por persona y
sitio). Protege el servicio de abusos.

**Qué hacer:** **esperar** los segundos que indica. Después aparece «Ya puedes volver a
preguntar.» y se puede seguir sin recargar.

Si pasa a menudo con uso normal, por ejemplo en un aula donde todos comparten la misma
conexión, pide al administrador que suba el **límite de preguntas** de tu sitio (puede
ponerlo entre 1 y 120 por minuto).

Si el límite se alcanza al **abrir** el chat, en lugar de ese aviso puede salir «No se
pudo cargar el asistente. Recarga la página para intentarlo de nuevo.». Espera un
minuto y recarga.

## «Hay muchas solicitudes en este momento»

En lugar del chat aparece una página con los colores del asistente y el aviso «Hay
muchas solicitudes en este momento», seguido de «Vuelve a intentarlo en N segundos.»

**Causa:** desde tu conexión se cargó el chat muchísimas veces en un minuto (el límite
de carga es 4 veces el de las preguntas al servidor). Suele pasar al recargar la página
muchas veces seguidas o cuando muchas personas comparten la misma conexión.

**Qué hacer:** espera los segundos que indica y recarga la página. Si pasa a menudo con
uso normal, pide al administrador que suba `WIDGET_IP_RATE_PER_MINUTE` (ver
[Puesta en marcha](puesta-en-marcha.md)).

## El chat incrustado se ve aplastado

El bloque de chat es muy bajo, el cuadro de escribir queda cortado o hay que desplazarse
mucho dentro de él.

**Causa:** el hueco (`div`) donde va el chat tiene una altura pequeña. Si el `div` tiene
altura, el chat ocupa exactamente esa altura.

**Solución**, elige una:

- **Dale más altura:** `style="height: 600px"`. Recomendamos al menos `500px`.

  ```html
  <div id="asistente-ibero" style="height: 600px"></div>
  ```

- **Quita la altura** para que el chat se ajuste solo (entre 440 y 720 píxeles):

  ```html
  <div id="asistente-ibero"></div>
  ```

Comprueba también que tu hoja de estilos no fija una altura a ese `div` (por ejemplo
con `max-height` o `height: 100%` dentro de un contenedor bajo).

**Qué vas a ver:** el chat con la cabecera, los mensajes y el cuadro de escribir
completos.

## En una aplicación (React, Vue, Angular) el chat no vuelve a aparecer

Tu aplicación cambia de ruta sin recargar la página. Al volver a la ruta del chat, el
hueco está vacío, o tu botón «Pregunta al asistente» no hace nada.

**Causa:** la aplicación borró el hueco del chat y creó uno nuevo, pero nadie le dijo
al chat que se montara otra vez.

**Solución:** usa el componente de [Instalación en aplicaciones](instalacion-frameworks.md)
(añade el script al montar la ruta), o llama a `window.AsistenteIbero.mount()` después
de crear el hueco. Ver [Controlar el chat con JavaScript](api-javascript.md#volver-a-montar-el-chat-en-aplicaciones-de-una-sola-página).

Los chats cuyo hueco desaparece se olvidan solos: `window.AsistenteIbero.open()` nunca
intenta abrir un bloque que ya no está en la página.

## La web usa https y el asistente http

Tu web empieza por `https://` y la línea del script por `http://`. El navegador bloquea
el script por seguridad. En la consola aparece `Mixed Content`.

**Solución:**

1. Cambia `http://` por `https://` en el `src` del script.
2. Si el servidor del asistente no funciona con `https://`, avisa al administrador: debe
   activarlo (ver [Puesta en marcha](puesta-en-marcha.md#https-y-proxy-inverso)). No hay
   forma segura de usar un asistente `http://` en una web `https://`.

Al revés (tu web en `http://` y el asistente en `https://`) funciona sin problema.

## La política de seguridad (CSP) de tu web bloquea el chat

Algunas webs tienen una **política de seguridad de contenidos** (CSP): una lista de los
servidores desde los que la página puede cargar cosas. Si tu web la tiene, hay que
añadir el servidor del asistente. Lo suele hacer quien administra el servidor de tu web.

Síntomas en la consola:

- `Refused to load the script 'https://chat.ejemplo.es/widget/v1/assets/widget.js'
  because it violates the following Content Security Policy directive: "script-src ..."`
  → no aparece nada.
- `Refused to frame 'https://chat.ejemplo.es/' because it violates the following Content
  Security Policy directive: "frame-src ..."` (o `child-src`, o `default-src`) → el botón
  aparece, pero el chat sale en blanco o bloqueado.

**Solución:** añade el origen del servidor del asistente (solo `https://` y el nombre,
sin rutas) a estas dos directivas de tu CSP:

```
script-src ... https://chat.ejemplo.es;
frame-src  ... https://chat.ejemplo.es;
```

Donde `...` son los valores que ya tienes. Por ejemplo, si tu cabecera era:

```
Content-Security-Policy: default-src 'self'; script-src 'self'; frame-src 'self'
```

pasa a ser:

```
Content-Security-Policy: default-src 'self'; script-src 'self' https://chat.ejemplo.es; frame-src 'self' https://chat.ejemplo.es
```

- Si tu CSP no tiene `frame-src` pero sí `child-src`, añádelo a `child-src`. Si solo
  tiene `default-src`, añade `frame-src` como arriba.
- No hace falta tocar `connect-src`: las conversaciones salen del marco del chat, no de
  tu página.
- Si el botón redondo aparece **sin forma** (un icono suelto, sin círculo ni color) y la
  consola menciona `style-src`, tu CSP bloquea los estilos internos del botón. Añade
  `'unsafe-inline'` a `style-src` o usa la forma incrustada (`data-mode="inline"`), que
  no lo necesita.

## Otros mensajes del chat

| Mensaje | Qué significa | Qué hacer |
|---|---|---|
| «Ha fallado la respuesta. Vuelve a intentarlo en unos segundos.» | El servidor no pudo generar la respuesta. | Pulsa **Reintentar**. Si se repite, avisa al administrador. |
| «Sin conexión. Comprueba tu conexión a internet y vuelve a intentarlo.» | El dispositivo no tiene internet. | Revisa la conexión y pulsa **Reintentar**. |
| «No se pudo cargar el asistente. Recarga la página para intentarlo de nuevo.» | El chat no pudo arrancar (el servidor no respondió o se superó el límite al abrirlo). | Espera un minuto y recarga la página. |
| «El asistente todavía no está disponible en este servidor. Vuelve a intentarlo más tarde.» | El servidor no tiene instalada la parte visual del chat. | Avisa al administrador. |
| «Hay muchas solicitudes en este momento. Vuelve a intentarlo en N segundos.» en lugar del chat | Desde tu conexión se cargó el chat muchísimas veces en un minuto (el límite de carga es 4 veces el de las preguntas al servidor). | Espera los segundos que indica y recarga. Ver [«Hay muchas solicitudes en este momento»](#hay-muchas-solicitudes-en-este-momento). |
