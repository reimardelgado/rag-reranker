# Instalación en aplicaciones (React, Vue, Angular) y otros gestores

Esta guía cubre:

- [Aplicaciones de una sola página](#aplicaciones-de-una-sola-página-react-vue-angular)
  hechas con React, Vue o Angular.
- [Moodle](#moodle) y [otros gestores de contenidos](#otros-gestores-de-contenidos).
- [Un `iframe` simple](#plan-b-un-iframe-simple), para cuando no se puede usar `<script>`.

En los ejemplos, cambia `https://chat.ejemplo.es` por la dirección del servidor del
asistente y `pk_TU_CLAVE` por la clave de tu sitio. El administrador tiene que haber
añadido el dominio de tu aplicación a los **dominios permitidos** (también el de
desarrollo, por ejemplo `http://localhost:5173`, si quieres probar en tu equipo).

## Aplicaciones de una sola página (React, Vue, Angular)

En estas aplicaciones la página no se recarga al cambiar de sección («ruta»). Hay dos
reglas:

1. **La burbuja se carga una sola vez**, en el HTML base de la aplicación. Se queda
   fija al cambiar de ruta. Si cargas el script otra vez, aparecerá una segunda burbuja.
2. **El chat incrustado se monta en un componente.** El componente crea el hueco, añade
   el script al montarse y limpia al desmontarse.

> **Importante:** el script tiene que ser un `<script>` normal creado con
> `document.createElement("script")` o escrito en el HTML. Si lo pegas dentro del JSX
> de React o de una plantilla de Vue/Angular, el navegador **no lo ejecuta**.

### Burbuja (React, Vue y Angular)

1. Abre el archivo HTML base de tu proyecto:
   - React con Vite y Vue con Vite: `index.html`, en la raíz del proyecto.
   - React con Create React App: `public/index.html`.
   - Angular: `src/index.html`.
2. Pega esta línea **justo antes** de `</body>`:

   ```html
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
   ```

3. Arranca la aplicación (`npm run dev`, `ng serve`...) y ábrela.

**Qué vas a ver:** el botón redondo en la esquina. Navega a otra ruta: el botón sigue
ahí y, si el chat estaba abierto, sigue abierto con la conversación.

Si tu framework genera el HTML en el servidor (Next.js, Nuxt, Angular con SSR), pega la
línea en la plantilla HTML común o usa el componente de scripts del framework, y
comprueba que se carga **una sola vez**.

### Chat incrustado en React

Crea el archivo `AsistenteIbero.jsx` (o `.tsx`):

```jsx
import { useEffect, useRef } from "react";

const LOADER = "https://chat.ejemplo.es/widget/v1/assets/widget.js";

export function AsistenteIbero({ siteKey, height = 600 }) {
  const box = useRef(null);

  useEffect(() => {
    const container = box.current;
    if (!container) return;
    // Un id nuevo en cada montaje: el script apunta a este hueco y no a otro.
    const id = "asistente-ibero-" + Math.random().toString(36).slice(2);
    container.id = id;
    const script = document.createElement("script");
    script.src = LOADER;
    script.setAttribute("data-site-key", siteKey);
    script.setAttribute("data-mode", "inline");
    script.setAttribute("data-target", "#" + id);
    document.body.appendChild(script);
    return () => {
      script.remove();
      container.replaceChildren(); // quita el chat al salir de la ruta
    };
  }, [siteKey]);

  return <div ref={box} style={{ height }} />;
}
```

Úsalo en la página que quieras:

```jsx
<AsistenteIbero siteKey="pk_TU_CLAVE" height={640} />
```

**Qué vas a ver:** el recuadro del chat dentro de esa página. Al ir a otra ruta,
desaparece; al volver, se monta de nuevo con la conversación de la pestaña.

En modo desarrollo, React (`StrictMode`) monta los componentes dos veces. El código de
arriba ya lo tiene en cuenta: solo queda un chat.

**Si prefieres no añadir el script en cada montaje** (por ejemplo, porque ya lo cargas
una vez en el HTML base con su `data-target`), basta con crear el hueco con el mismo
`id` y llamar a `window.AsistenteIbero.mount()` cuando la ruta se haya pintado:

```jsx
useEffect(() => {
  window.AsistenteIbero?.mount();
}, []);
```

`mount()` monta los scripts del chat nuevos y vuelve a montar los chats cuyo hueco se
creó de nuevo; los que ya están montados no se tocan. Ver
[Controlar el chat con JavaScript](api-javascript.md#volver-a-montar-el-chat-en-aplicaciones-de-una-sola-página).

### Chat incrustado en Vue 3

Crea el componente `AsistenteIbero.vue`:

```vue
<template>
  <div ref="box" :style="{ height: height + 'px' }"></div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue";

const LOADER = "https://chat.ejemplo.es/widget/v1/assets/widget.js";
const props = defineProps({
  siteKey: { type: String, required: true },
  height: { type: Number, default: 600 },
});
const box = ref(null);
let script = null;

onMounted(() => {
  const id = "asistente-ibero-" + Math.random().toString(36).slice(2);
  box.value.id = id;
  script = document.createElement("script");
  script.src = LOADER;
  script.setAttribute("data-site-key", props.siteKey);
  script.setAttribute("data-mode", "inline");
  script.setAttribute("data-target", "#" + id);
  document.body.appendChild(script);
});

onBeforeUnmount(() => {
  if (script) script.remove();
  if (box.value) box.value.replaceChildren();
});
</script>
```

Úsalo así:

```vue
<AsistenteIbero site-key="pk_TU_CLAVE" :height="640" />
```

**Qué vas a ver:** lo mismo que en React: el chat dentro de la vista, que se monta y se
desmonta con la ruta.

### Chat incrustado en Angular

Crea el componente `asistente-ibero.component.ts`:

```ts
import {
  AfterViewInit, Component, ElementRef, Input, OnDestroy, ViewChild,
} from "@angular/core";

const LOADER = "https://chat.ejemplo.es/widget/v1/assets/widget.js";

@Component({
  selector: "app-asistente-ibero",
  standalone: true,
  template: `<div #box [style.height.px]="height"></div>`,
})
export class AsistenteIberoComponent implements AfterViewInit, OnDestroy {
  @Input({ required: true }) siteKey!: string;
  @Input() height = 600;
  @ViewChild("box", { static: true }) box!: ElementRef<HTMLDivElement>;
  private script?: HTMLScriptElement;

  ngAfterViewInit(): void {
    const id = "asistente-ibero-" + Math.random().toString(36).slice(2);
    this.box.nativeElement.id = id;
    this.script = document.createElement("script");
    this.script.src = LOADER;
    this.script.setAttribute("data-site-key", this.siteKey);
    this.script.setAttribute("data-mode", "inline");
    this.script.setAttribute("data-target", "#" + id);
    document.body.appendChild(this.script);
  }

  ngOnDestroy(): void {
    this.script?.remove();
    this.box.nativeElement.replaceChildren();
  }
}
```

Impórtalo en el componente de la página y úsalo:

```html
<app-asistente-ibero siteKey="pk_TU_CLAVE" [height]="640"></app-asistente-ibero>
```

Si usas Angular con renderizado en el servidor (SSR), ejecuta el contenido de
`ngAfterViewInit` solo en el navegador (con `isPlatformBrowser`).

**Qué vas a ver:** el chat dentro del componente.

### Abrir el chat desde tu código

`window.AsistenteIbero.open()` abre la burbuja desde un botón tuyo. Ver
[Controlar el chat con JavaScript](api-javascript.md). Al cambiar de ruta no hace falta
limpiar nada más: si el hueco de un chat incrustado desaparece, `open()` deja de
apuntar a él. En TypeScript, declara el tipo una vez:

```ts
declare global {
  interface Window {
    AsistenteIbero?: { open(): void; close(): void; toggle(): void; mount(): void };
  }
}
export {};
```

## Moodle

### La burbuja en todo Moodle

Lo hace quien administra Moodle (no un profesor):

1. Entra como administrador del sitio.
2. Ve a **Administración del sitio → Apariencia → HTML adicional**.
3. En la casilla **Antes de cerrar BODY**, pega:

   ```html
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="bubble" defer></script>
   ```

4. Pulsa **Guardar cambios**.

**Qué vas a ver:** el botón redondo en todas las páginas de Moodle.

### El chat dentro de un curso

1. Activa la edición del curso.
2. Añade un bloque o recurso que acepte HTML (por ejemplo un **bloque de texto** o
   una **página**).
3. En el editor, cambia a la vista de código HTML (el botón `<>` o «HTML»).
4. Pega el código del chat incrustado:

   ```html
   <div id="asistente-ibero" style="height: 600px"></div>
   <script src="https://chat.ejemplo.es/widget/v1/assets/widget.js" data-site-key="pk_TU_CLAVE" data-mode="inline" data-target="#asistente-ibero" defer></script>
   ```

5. Guarda.

Moodle puede **borrar** el `<script>` al guardar, según sus ajustes de seguridad. Si al
volver a abrir el editor el código ya no está, usa el [`iframe` simple](#plan-b-un-iframe-simple)
o pide al administrador de Moodle que permita ese contenido.

## Otros gestores de contenidos

Casi todos los gestores (Joomla, Drupal, Wix, Squarespace...) tienen una opción para
pegar HTML. Suele llamarse «código personalizado», «HTML», «insertar código» o
«inyección de código».

1. Para la **burbuja en toda la web**, busca la opción de código en el **pie de página**
   (footer) o en la **cabecera** (header) de todo el sitio, y pega la línea de `bubble`.
2. Para el **chat en una página**, añade un bloque o módulo de HTML en esa página y pega
   el código de `inline` (el `div` y el `script`).
3. Si el gestor borra el `<script>`, usa el [`iframe` simple](#plan-b-un-iframe-simple).

**Ojo con los gestores que meten tu código en su propio marco.** Algunos constructores
de webs no ponen tu HTML directamente en la página: lo meten en un `iframe` suyo, con
otra dirección. Entonces el chat queda dentro de dos marcos y el navegador exige que
**todas** esas direcciones estén entre los dominios permitidos. Si no se puede saber
cuál es esa dirección, usa la forma «página completa» **sin** `data-target` (solo pone
un enlace que abre el chat fuera de tu página) o un enlace normal a la dirección del
chat.

## Plan B: un `iframe` simple

Si no puedes usar `<script>`, pega este `iframe`. Muestra el chat incrustado igual que
`data-mode="inline"`:

```html
<iframe src="https://chat.ejemplo.es/widget/v1/frame?key=pk_TU_CLAVE&mode=inline" title="Chat del Asistente Íbero UJA" style="display:block;width:100%;height:600px;border:0"></iframe>
```

**Qué vas a ver:** el recuadro del chat de 600 píxeles de alto.

Diferencias con el script:

- La altura es **fija**: cambia `600px` si hace falta. No se ajusta sola al contenido.
- No hay burbuja ni `window.AsistenteIbero`.
- Para un chat a página completa, usa `mode=page` y dale al `iframe` `height:100vh`.
- El dominio de tu web tiene que estar igualmente entre los **dominios permitidos**.
