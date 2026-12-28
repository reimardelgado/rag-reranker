# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

- Backend existente: Python 3.11 + FastAPI (`backend/`), pipeline RAG (Chroma, BM25, reranker, Gemini u Ollama), búsqueda web opcional (SearXNG o Gemini).
- Frontend nuevo (widget y panel de administración): delegated: Preact + TypeScript + Vite. Paquete liviano para cargar en páginas ajenas; el chat vive en un iframe aislado para que los estilos del sitio anfitrión no lo rompan ni al revés.

## Users

Tres públicos confirmados, todos en páginas donde se instala el chatbot:

- **Público general y visitantes** de portales (turismo, cultura, patrimonio) que hacen preguntas sueltas y quieren respuestas claras y rápidas.
- **Estudiantes e investigadores** que hacen consultas profundas y necesitan ver las fuentes y los documentos de origen.
- **Personal interno de instituciones** que consulta documentación propia desde sus sistemas.

Usuarios secundarios:

- **Administradores**, que gestionan la configuración: sitios, funciones como la búsqueda externa en internet, contenido y apariencia.
- **Integradores**, que instalan el chatbot en una página y pueden no ser técnicos.

## Product Purpose

Un chatbot que responde preguntas apoyándose en el fondo documental del grupo de investigación en arqueología de la Universidad de Jaén (RAG sobre sus PDFs). Se puede agregar a otros portales, páginas web y sistemas con una instalación sencilla y documentada.

El éxito es que cualquier sitio lo instale sin ayuda técnica, que las respuestas se apoyen en documentos verificables y que los administradores controlen desde un panel qué puede hacer el chatbot en cada sitio.

## Positioning

Responde primero desde documentación arqueológica curada por un grupo de investigación universitario, no desde conocimiento genérico. Solo recurre a internet cuando el fondo documental no alcanza, y únicamente si el administrador lo permite.

## Operating Context

- Se inserta en sitios de terceros con una línea de `<script>`, como etiqueta embebida o como iframe.
- Convive con estilos y frameworks desconocidos del sitio anfitrión.
- Cada sitio tiene su propia clave, dominios permitidos, apariencia, tono y funciones; también hay valores globales por defecto.
- Panel de administración con usuarios y contraseñas locales y registro de cambios.

## Capabilities and Constraints

- **v1 solo texto.** La generación de imágenes queda para una versión posterior.
- **Respuestas en streaming**, con las fuentes visibles según la configuración: ocultas, en lista o plegables.
- **Búsqueda externa en internet** activable y desactivable desde el panel (modos `off`, `fallback`, `always`), con presupuesto y cortacircuitos.
- **Tono configurable por sitio**, por ejemplo cercano (tú) o formal (usted).
- **Una sola réplica del backend** por ahora; la configuración vive en SQLite.
- **Documentación para integradores en español.**
- **Sin decidir:** el nombre definitivo del chatbot (se propondrá uno provisional que se podrá cambiar).

## Brand Commitments

- **Marco institucional:** es parte del trabajo del grupo de investigación de arqueología de la Universidad de Jaén.
- **Sin marca ni nombre propio** por ahora.
- **Nombre editable:** el nombre que se elija debe poder cambiarse más adelante sin tocar código.
- **Personalización por sitio:** cada sitio puede personalizar nombre visible, logo, colores y saludo.

## Evidence on Hand

- **Corpus:** PDFs ingeridos de arqueología íbera, por ejemplo `Jaen_tierra_ibera_DEFINITIVO.pdf`; el registro de ingesta está en `backend/.ingest_progress/`.
- **Documentación técnica existente:** `README.md` y `docs/`.
- **Lo que no hay:** testimonios, métricas de uso ni casos de clientes. No se deben inventar.

## Product Principles

1. **Primero los documentos.** Cada respuesta indica de dónde sale, y lo externo solo entra cuando está permitido.
2. **Instalar es copiar y pegar.** Un integrador no técnico tiene que poder hacerlo leyendo una sola página.
3. **El sitio anfitrión manda en su casa.** El widget no rompe la página ni la página rompe el widget; la apariencia se adapta a cada sitio.
4. **Control visible y reversible.** Toda configuración se gestiona desde el panel y queda auditada.

## Accessibility & Inclusion

- Uso completo con teclado y lector de pantalla.
- Contraste AA.
- Respeta `prefers-reduced-motion`.
- Funciona en móvil.
- El público general incluye personas mayores y visitantes no técnicos.
