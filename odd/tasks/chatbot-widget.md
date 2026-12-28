# Feature: chatbot-widget

Turn the RAG backend into an embeddable chatbot (widget for third-party sites) with a managed configuration panel and integrator documentation.
Branch `feat/chatbot-widget` (from `dev` bc2b1a1). Architecture map: Engram `architecture/embeddable-chatbot-widget`.

## Specs

- **S1** — "hacerlo un chatbot, con una interfaz amigable"
- **S2** — "que podamos agregar o instalar en otros portales, páginas web y/o sistemas que lo requieran"
- **S3** — "una opción donde podamos tener las configuraciones y poder gestionarlas, por eejemplo, el activar y desactivar la búsqueda externa en internet"
- **S4** — "Como skill para el diseño del chatbot utiliza impeccable para obtener un diseno de calidad y profesional"
- **S5** — "Todo debe tener su documentación legible y entendible para cualquier usuario que lo quiera incluir en su página"
- **S6** — Multi-site (L2): "Varios sitios, cada uno con su clave (Recomendado)" — "Cada portal tiene clave, dominios, apariencia y funciones propias; hay valores globales por defecto"
- **S7** — Admin login (L2): "Usuario y contraseña locales (Recomendado)" — "Usuarios admin guardados en la BD, con sesión segura; SSO se puede sumar más adelante"
- **S8** — Images (L2): "No, solo texto en la v1 (Recomendado)"
- **S9** — Integrator docs language (L2): "Español"
- **S10** — Approved first steps (L3, approving the proposal): "Creo la rama `feat/chatbot-widget` y el documento `odd/tasks/chatbot-widget.md`", "F0: corro `impeccable init` y `shape` para definir el producto y la identidad visual", "F1: empiezo por el backend con tests primero: configuración persistente y cierre de los endpoints que hoy están abiertos". Open endpoints named in the proposal: "`/ingest`, `/rebuild_bm25`, `/retrieve_debug` y el chat no piden autenticación"; "CORS está en `*` y además permite credenciales"; "Cuando falla, `/answer` devuelve el texto del error tal cual".
- **S11** — Visual presets (L7): "me gustaría que por defecto tenga Cerámica íbera pero que en la configuración tenga la opción de cam…" (message truncated in the transcript; read as: the other presented styles, "Cuaderno de excavación" and "Lo habitual", selectable in the configuration). Default preset `ceramica`; per-site `site.theme.preset` in `ceramica|cuaderno|habitual`.
- **S12** — Colors (L8): "en la configuración debe permitir el cambio de colores para que se pueda poner en dependecia del sistema donde se instale". Per-site `site.theme.colors` (primary, on_primary, header_bg, header_text, background, surface, text, user_bubble, user_text) over preset defaults, AA-validated.

## Tasks

| ID | Specs | Route | Commit |
|---|---|---|---|
| T1 | S1, S4, S11 | inline — PRODUCT.md, brief confirmed, direction chosen (Cerámica íbera, seed:8f9a57427f561a70), contract in .impeccable/surfaces/widget.md; DESIGN.md is written at finish (T8) | 8370617 |
| T2 | S3, S10 | worker — persistent settings store (SQLite) + web-search mode/shadow persisted across restarts. Risk: item 1, 3 — done, verified (B1 fixed) | 340661c, 128971f |
| T3 | S2, S10 | worker — hardening: admin auth on `/ingest`, `/rebuild_bm25`, `/retrieve_debug`, `/rerank_test`; CORS without `*`+credentials; no raw exception text in `/answer`. Risk: item 2, 3 — done, verified statically + 516 tests; chat.py leak fixed | 51749df, 9f98a83 |
| T4 | S2, S6, S11, S12 | done — worker, verify PASS (A1/A2 fixed in 57ca0e8) — sites + site keys + origin allowlist + rate limit + `/widget/v1` chat SSE (text only, S8) | ca0a33b, 57ca0e8 |
| T5 | S1, S2, S4, S11, S12 | done (visual check deferred to T8) — widget loader + iframe chat app (Preact + TS), three token presets, default ceramica, built to .impeccable/mocks/decision/model-pick.html | 12fb8eb |
| T6 | S3, S6, S7, S11, S12 | done — T6a backend (verify PASS) + T6b panel workbench — admin API + local login + admin panel (features, sites, snippet, content, audit) | 7bff971, b9c91fb |
| T7 | S5, S9 | done — `docs/widget/` integrator docs (Spanish), demo page, compose service | 70c0ac1 |
| T8 | S4 | done — T8a gap fixes (verify PASS) + T8b impeccable finish review (degraded inline; fix → ship) + DESIGN.md | 49203ea, a35dadf, 1a80c68 |
| T9 | S1, S2, S12 | done — polish: styled unavailable page, friendly HTML 429 on /frame, AA gate only for changed theme | 6ba168c |

## Log

- **L1** (user, original request): "analiza todo lo que se tiene del proyecto y planifica como sería hacerlo un chatbot, con una interfaz amigable y que podamos agregar o instalar en otros portales, páginas web y/o sistemas que lo requieran. Esto debe incluir una opción donde podamos tener las configuraciones y poder gestionarlas, por eejemplo, el activar y desactivar la búsqueda externa en internet. Como skill para el diseño del chatbot utiliza impeccable para obtener un diseno de calidad y profesional. Todo debe tener su documentación legible y entendible para cualquier usuario que lo quiera incluir en su página"
- **L2** (user decisions): multi-site "Varios sitios, cada uno con su clave (Recomendado)"; login "Usuario y contraseña locales (Recomendado)"; images "No, solo texto en la v1 (Recomendado)"; docs "Español".
- **L3** (user): "si, arranca con los 3 puntos"
- **L4** (evidence, explorer): no frontend/JS toolchain in repo; config env-only at startup (`backend/config.py`, `app.py:78-101`); only runtime switch is `/admin/web-search` (`backend/web_search.py:474-490,614-635`), lost on restart; CORS `*` + credentials (`app.py:111-117`); `/answer` returns raw exception text in 502 (`app.py:633-640`); impeccable skill at `C:\Users\reima\.claude\plugins\cache\impeccable\impeccable\4.13.16\skills\impeccable\SKILL.md`.
- **L5** (user, impeccable init/shape): users "Público general / visitantes, Estudiantes e investigadores, Personal interno de una institución"; brand "este trabajo es parte del trabajo del grupo de investigación de arqueología de la Universida de Jaén. No tiene marca o nombre propio, podemos sugir uno pero que podamos actualizar luego"; tone "Configurable por sitio"; name "Asistente Íbero UJA"; format "Burbuja flotante que abre un panel, Incrustado dentro de la página, Página completa propia"; welcome "Saludo + preguntas sugeridas".
- **L6** (verify T2): FAIL on B1 (non-JSON stored value crashed startup) → fixed in 128971f with test (RED observed). A1 partial write documented. Verify T3: no blockers; advisory chat.py 502 leak fixed in 9f98a83 (RED observed); open: `.env.example` lacks `ADMIN_API_TOKEN`/`CORS_ALLOW_ORIGINS` (guarded file, needs manual edit); FastAPI parses body before auth dependency (422 / upload buffered) → address with middleware guard in T4. Full suite 516 passed (uv offline env, pinned deps).
- **Slice note**: branch past ~400 lines after 4 commits (T2+T3 slice); choose delivery shape (chained PRs) when publishing.
- **L7** (user, impeccable decision page): chose "Cerámica íbera" (model-pick). Then: "me gustaría que por defecto tenga Cerámica íbera pero que en la configuración tenga la opción de cam…"
- **L8** (user): "en la configuración debe permitir el cambio de colores para que se pueda poner en dependecia del sistema donde se instale"
- **L9** (verify T4): PASS; A1 provider text in mid-stream SSE error and A2 stored origins not revalidated for CSP fixed (57ca0e8, RED observed). Open advisories: A3 rate-limit LRU flush with many IPs, /frame and /assets not rate limited; A4 Windows case-insensitive asset names (harmless). T5 widget: 52 vitest tests, loader 3.51 kB gz, served at /widget/v1/assets/widget.js; visual render not yet checked.
- **L10** (user, impeccable admin layout round): chose "Mesa con vista previa" (workbench); brief at .impeccable/surfaces/admin.md.
- **L11** (verify T6a, 7bff971): PASS, 922 tests; session/CSRF/origin/lockout/enumeration/cookie/upload/static/migration/`set` differential all observed. Advisories: A1 ~5 ms timing delta known vs unknown user; A2 `_safe_filename` accepts `..` (harmless); A3 docs/admin.md §6 wording on old backend vs v3 DB unconfirmed; S11/S12 via admin API covered by suite only (verifier probe did not run) — re-check in T8.
- **L12** (T7 report): doc-vs-code gaps → T8a: /frame 404 shows raw JSON; page mode only a link; no SPA pruning; Guardar enabled with AA failures; preview console noise; README restart vs up -d; broken README link; Dockerfile lacks --proxy-headers; /frame and /assets not rate limited (A3).
- **L13** (verify T8a, 49203ea + a35dadf): PASS; 928 backend, 18 loader tests; Dockerfile CMD exercised in a real container (exec PID1, safe expansion); fresh `docker build` not run (base image needs network). Advisories: A1 429 on /frame is JSON; A2 AA gate blocks unrelated saves if stored theme fails; A3 mount() accepts any unseen */widget.js script; A4 mixed loader versions.
- **L14** (T8b): degraded inline finish review → fix (8 material fixes) → ship at scope; DESIGN.md + .impeccable/design.json written; widget 83, admin 40 tests; loader 4.15 kB gz. Open: unavailable page is a plain system-font page (backend); detector advisories kept on purpose.
- **L15** (user, after a live test against the real backend with two sites: Cerámica íbera and an institutional palette): "ya quedaron bien los 3 escenarios y me parece muy bien el resultado"
- **L16** (user): "continua con lo que sigue" → T9 minor pending items + PR plan (no push without explicit permission).
- **L17** (T9): styled unavailable page, HTML 429 on /frame with Retry-After, AA gate only when the theme is dirty plus a stored-failure notice; backend 932, admin 44 tests.
- **L18** (user chose "7 PRs encadenados"): published stacked on `dev`: #15 settings-security, #16 widget-api, #17 widget, #18 admin-api, #19 admin-ui, #20 docs-delivery, #21 final (feat/chatbot-widget). No CI configured on the repo.
