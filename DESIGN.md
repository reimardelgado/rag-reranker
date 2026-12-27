---
name: Asistente Íbero UJA
description: Embeddable research chat and its admin workbench, painted in the Cerámica íbera world.
colors:
  fired-clay: "#d9b48f"
  clay-soft: "#e7ccae"
  pale-slip: "#f2e6d6"
  slip-paper: "#fbf6ef"
  iron-oxide-wine: "#6b2a1e"
  wine-deep: "#551f15"
  kiln-ink: "#1e1712"
  burnt-umber: "#4a3528"
  clay-line: "#c9a98a"
  field-umber: "#8a6a4d"
  rust-warning: "#7a2e00"
  rust-wash: "#f7dccb"
  olive-ok: "#2f5d3a"
  olive-wash: "#dde8d6"
  humus: "#3b2a1e"
  survey-tape: "#ff4f8b"
  sieve-paper: "#e6e0d3"
  card-paper: "#efeadf"
  habitual-blue: "#2563eb"
  habitual-mist: "#f3f4f6"
  habitual-ink: "#111827"
  white: "#ffffff"
typography:
  display:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "22px"
    fontWeight: 600
    lineHeight: 1.25
  title:
    fontFamily: "Alegreya, Georgia, serif"
    fontSize: "18px"
    fontWeight: 600
    lineHeight: 1.25
  body:
    fontFamily: "Alegreya Sans, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Alegreya Sans, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 700
    lineHeight: 1.35
  meta:
    fontFamily: "Alegreya Sans, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 400
    lineHeight: 1.35
  mono:
    fontFamily: "Red Hat Mono, ui-monospace, monospace"
    fontSize: "13px"
    fontWeight: 500
    lineHeight: 1.4
  cuaderno-body:
    fontFamily: "Atkinson Hyperlegible, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  cuaderno-title:
    fontFamily: "Atkinson Hyperlegible, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 700
    lineHeight: 1.3
  habitual-title:
    fontFamily: "system-ui, -apple-system, Segoe UI, Roboto, sans-serif"
    fontSize: "16px"
    fontWeight: 600
    lineHeight: 1.3
rounded:
  tail: "4px"
  field: "8px"
  preset-card: "10px"
  card: "12px"
  bubble: "14px"
  habitual-bubble: "16px"
  habitual-control: "10px"
  pill: "999px"
  square: "0px"
spacing:
  s1: "4px"
  s2: "8px"
  s3: "12px"
  s4: "16px"
  s5: "24px"
  s6: "32px"
components:
  send-button:
    backgroundColor: "{colors.iron-oxide-wine}"
    textColor: "{colors.pale-slip}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 24px"
    height: "44px"
  composer-input:
    backgroundColor: "#faf5ef"
    textColor: "{colors.kiln-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.pill}"
    padding: "0 16px"
    height: "44px"
  suggestion-chip:
    backgroundColor: "{colors.pale-slip}"
    textColor: "{colors.iron-oxide-wine}"
    typography: "{typography.meta}"
    rounded: "{rounded.pill}"
    padding: "6px 12px"
  bubble-assistant:
    backgroundColor: "{colors.clay-soft}"
    textColor: "{colors.kiln-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.bubble}"
    padding: "12px 16px"
  bubble-user:
    backgroundColor: "{colors.iron-oxide-wine}"
    textColor: "{colors.pale-slip}"
    typography: "{typography.body}"
    rounded: "{rounded.bubble}"
    padding: "12px 16px"
  chat-header:
    backgroundColor: "{colors.fired-clay}"
    textColor: "{colors.kiln-ink}"
    typography: "{typography.title}"
    padding: "12px 16px"
  source-tag-internet:
    backgroundColor: "{colors.kiln-ink}"
    textColor: "{colors.clay-soft}"
    rounded: "{rounded.tail}"
    padding: "0 6px"
  admin-primary:
    backgroundColor: "{colors.iron-oxide-wine}"
    textColor: "{colors.pale-slip}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "0 20px"
    height: "40px"
  admin-primary-hover:
    backgroundColor: "{colors.wine-deep}"
  admin-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.wine-deep}"
    rounded: "{rounded.pill}"
    padding: "0 20px"
    height: "40px"
  admin-input:
    backgroundColor: "{colors.white}"
    textColor: "{colors.kiln-ink}"
    typography: "{typography.body}"
    rounded: "{rounded.field}"
    padding: "0 10px"
    height: "38px"
  admin-card:
    backgroundColor: "{colors.slip-paper}"
    textColor: "{colors.kiln-ink}"
    rounded: "{rounded.card}"
    padding: "16px"
  preset-card:
    backgroundColor: "{colors.slip-paper}"
    textColor: "{colors.kiln-ink}"
    rounded: "{rounded.preset-card}"
    padding: "10px 12px"
  toast:
    backgroundColor: "{colors.kiln-ink}"
    textColor: "{colors.slip-paper}"
    typography: "{typography.label}"
    rounded: "{rounded.pill}"
    padding: "10px 16px"
---

# Design System: Asistente Íbero UJA

## Overview

**Creative North Star: "The Painted Vessel"**

This is a new visual world, **"Cerámica íbera"**, created for this product; nothing in it is inherited from an earlier brand. The chat is read as an Iberian painted pot: a fired-clay header, a pale-slip ground, and an iron-oxide wine that does two jobs at once, painting the motifs and marking every action. The signature move is a band of painted concentric semicircles between ruled lines, drawn as line in CSS gradients, never as an image or a texture.

The world serves a working tool. The widget is a standard chat (header, conversation log, composer) and the admin panel is a standard settings workbench (top bar, tabs, form, live preview). The world lends type, palette, density and the one painted band; it never supplies layout, navigation or controls. The usual blue-and-white help-desk look is kept out of the default; it exists only as the opt-in "Lo habitual" preset.

**Presets are token sets over one markup.** The three styles a site can pick (`ceramica`, the default; `cuaderno`; `habitual`) share the same DOM and behavior. They differ only in the `html[data-preset]` scope (fonts, radii, border weight, motif rules) and in nine site-configurable color tokens. A site's own colors override any of the nine; everything else (hover, lines, muted text, the band paint) is derived from them, so a palette re-skins the whole panel and the launcher.

**Key Characteristics:**
- Warm earthen light theme: clay, slip and ink, with wine as the single action color.
- One painted band of concentric semicircles; in the admin it appears only in the top bar and the login card.
- Pill-shaped controls and 14px bubbles with a 4px "tail" corner on the speaker's side.
- Sources are first-class: numbered, with internet sources tagged and marked as unverified.
- Every text/ground pair is AA (4.5:1) in every preset and in every accepted custom palette.

## Colors

An earthen palette with one committed accent: wine marks actions and paints the motifs; clay holds the header; slip is the reading ground.

### Primary
- **Iron-oxide wine** (#6b2a1e): the `primary` token (`--c-action`). Enviar, the user's bubble, chip and button outlines, link and source-number text (`--c-accent-text` when it passes AA on both grounds), and the band paint (`--c-band`).
- **Wine deep** (#551f15): admin hover on primary buttons and ghost-button text.

### Secondary
- **Fired clay** (#d9b48f): the chat header (`header_bg`) and the composer's top rule.
- **Clay soft** (#e7ccae): the assistant bubble (`surface`) and the admin preview stage.

### Neutral
- **Pale slip** (#f2e6d6): the conversation ground (`background`), text on wine (`on_primary`, `user_text`), and the admin page ground.
- **Slip paper** (#fbf6ef): admin top bar, cards, preset cards and dialogs.
- **Kiln ink** (#1e1712): all body text (`text`, `header_text`), focus rings and the internet source tag.
- **Burnt umber** (#4a3528): admin meta text; **Clay line** (#c9a98a): admin hairlines; **Field umber** (#8a6a4d): admin field borders.
- State colors in the admin only, never as decoration: **Rust warning** (#7a2e00) on **Rust wash** (#f7dccb) for AA failures and errors; **Olive ok** (#2f5d3a) on **Olive wash** (#dde8d6) for "Activa"/success.

### The nine site-configurable color keys

Each key maps to one CSS custom property written on the frame's `<html>` by `widget/src/lib/theme.ts`.

| Key (`site.theme.colors`) | Custom property | Cerámica íbera | Cuaderno de excavación | Lo habitual |
|---|---|---|---|---|
| `primary` | `--c-action` | #6b2a1e | #ff4f8b | #2563eb |
| `on_primary` | `--c-on-action` | #f2e6d6 | #1e1712 | #ffffff |
| `header_bg` | `--c-header-bg` | #d9b48f | #3b2a1e | #2563eb |
| `header_text` | `--c-header-text` | #1e1712 | #e6e0d3 | #ffffff |
| `background` | `--c-bg` | #f2e6d6 | #e6e0d3 | #ffffff |
| `surface` | `--c-surface` | #e7ccae | #efeadf | #f3f4f6 |
| `text` | `--c-text` | #1e1712 | #1e1712 | #111827 |
| `user_bubble` | `--c-user-bg` | #6b2a1e | #3b2a1e | #2563eb |
| `user_text` | `--c-user-text` | #f2e6d6 | #e6e0d3 | #ffffff |

**AA pairs** (4.5:1, validated by the backend on save, by the admin form before Guardar, and again in the frame, which drops a failing override back to the preset color):

| Pair | Cerámica | Cuaderno | Habitual |
|---|---|---|---|
| `on_primary` on `primary` | 8.64 | 5.68 | 5.17 |
| `header_text` on `header_bg` | 9.17 | 10.40 | 5.17 |
| `text` on `background` | 14.38 | 13.46 | 17.74 |
| `text` on `surface` | 11.50 | 14.75 | 16.12 |
| `user_text` on `user_bubble` | 8.64 | 10.40 | 5.17 |

**Derived tokens** (never configured directly):
- `--c-accent-text`: `primary` when it passes AA on `background` and `surface`, else `text` (Cuaderno's pink therefore never carries text).
- `--c-muted` / `--c-header-muted`: the softest blend of the text toward its ground that keeps AA on every ground it sits on (Cerámica: #5e554d at 5.92/4.73; header #564638 at 4.67).
- `--c-field`: the background lifted 60% toward white when the text is darker than the ground.
- `--c-band`: the paint for header motifs. `primary` when it reaches 3:1 against `header_bg`, else `header_text`, so a palette with the same color for header and actions (an institutional green #0b3d2e, for example) still shows the band in white.
- `--c-action-hover`, `--c-line`, `--c-field-border`, `--c-chip-hover`: `color-mix()` blends of the tokens above.

### Named Rules

**The One Paint Rule.** Wine (or the site's `primary`) is the only color that marks actions; the same paint draws the band. Nothing else in the panel is saturated.

**The Contrast Is Data Rule.** A color is accepted only when all five text/ground pairs reach 4.5:1. A palette that fails is never "close enough": Guardar stays disabled, the server refuses it, and the frame falls back to the preset.

## Typography

**Display font:** Alegreya (600), with Georgia as fallback. A calligraphic book serif used only for the chat name and admin headings.
**Body font:** Alegreya Sans (400/500/700): humanist, warm, compact enough for a 400px panel.
**Mono:** Red Hat Mono (500/700) for data only: hex values, site keys, code snippets, audit keys, and the Cuaderno field numbers.
All faces are self-hosted from `@fontsource` (Latin subsets); the admin panel's CSP allows no `data:` fonts.

### Hierarchy
- **Display** (600, 22px, 1.25): admin page titles and dialog titles.
- **Title** (600, 18px, 1.25): the chat name in the header; admin section headings.
- **Body** (400, 15px, 1.5): messages, inputs, form text. Bubbles cap at 340px (about 60 characters).
- **Label** (700, 13–15px): Enviar and buttons (15px), field labels and source summary (13px).
- **Meta** (400, 13px, 1.35): status line, chips, sources list, footer, hints.

Preset type: **Cuaderno** swaps to Atkinson Hyperlegible (title 700 15px/1.3) with Red Hat Mono for "F-1" field labels and strata numbers; **Lo habitual** uses the system UI stack (title 600 16px/1.3).

## Layout

- **Widget frame:** a four-row grid (header, scrolling log, composer, footer) filling the iframe. Bubble panel 400×640 on desktop (max `100vh − 108px`), full screen at ≤480px. Inline blocks report their content height (440–720px). Page mode centers the panel at 760px max with side rules.
- **Log:** messages stack from the bottom (`margin-top: auto`), 12px between turns, 16px padding (12px at ≤380px). Narrow screens down to 320px keep every label on one line except long file names, which wrap anywhere.
- **Admin workbench:** a sticky top bar (60px row + 16px band + section nav), then a two-column grid: form `minmax(0, 1fr)` and a 480px sticky preview stage on clay-soft. At ≤1280px the color grid drops from 3 to 2 columns; at ≤1100px the preview becomes a drawer opened by a floating "Vista previa" button; at ≤720px every grid is one column. Sections without a preview (Inicio, Contenido, Usuarios, Registro) use the full width up to 1200px.
- **Spacing rhythm:** 4 · 8 · 12 · 16 · 24 · 32px (`--s1`…`--s6`), with more space above a heading than below it.

## Elevation & Depth

Mostly flat with tonal layering (slip, clay-soft, clay). Shadows appear only on floating things, always warm (ink at low alpha), offset and soft:
- Launcher: `0 6px 18px rgba(20,12,8,.28)`.
- Bubble panel: `0 18px 48px rgba(20,12,8,.30), 0 2px 6px rgba(20,12,8,.18)`.
- Admin menus and preview frame: `0 10px 28px rgba(30,23,18,.18)`; dialogs `0 20px 48px rgba(30,23,18,.35)`; toasts `0 8px 24px rgba(30,23,18,.3)`; the sticky save bar `0 -6px 18px rgba(30,23,18,.1)`.

## Shapes

Pills for every control (inputs, Enviar, chips, admin buttons, toasts, the circular launcher). Bubbles are 14px with a 4px tail corner on the speaker's side. Admin surfaces use 8px fields, 10px preset cards, 12px cards and 14px dialogs. Borders are 1.5px in Cerámica, 1px elsewhere. **Cuaderno** squares every corner (radius 0), including the launcher; **Lo habitual** uses 16px bubbles and 10px controls.

## Components

**Chat header.** Fired clay with kiln-ink text, a 36px seal (the semicircle motif painted in wine on slip, or the site logo), name, status line "En línea · responde con documentos", and a 40px outlined close button (bubble mode only). In Cerámica the painted band (34px: 3px rule, a 1.5px inner rule, 22px semicircles every 42px, 6px base rule) sits under it.

**Suggestion chips.** Up to four, 13px/500, wine outline on slip, pill, 32px minimum height; hover tints 12% wine; disabled at 60% opacity while an answer is running. Cuaderno renders them as full-width field cards numbered F-1…F-4.

**Bubbles.** Assistant on `surface` with ink text; user on `user_bubble` with `user_text`. Answers render paragraphs, bullet and numbered lists (a lead line followed by list lines becomes a paragraph plus a list), bold and https links. Streaming answers hide the sources until complete.

**Sources.** Numbered list under a hairline, 13px. Display is per site: hidden, list, or collapsed in a `<details>` "Fuentes (n)". Internet sources carry an ink "Internet" tag and a hidden "fuente de internet, no verificada". Cuaderno adds a stratigraphic column beside each answer: one layer per source, numbers on surface labels, internet layers dashed on top.

**Composer.** 44px pill input on the lifted field color with a 1.5px border at 55% ink, placeholder in the muted token; Enviar is a 44px wine pill that stays wine at rest; it is disabled only while busy, offline or rate limited (55% opacity). An empty submit only returns the focus to the field.

**States.** Thinking: three wine dots pulsing (static under reduced motion), announced as "<nombre> está escribiendo…". Errors are an "errata" block between double wine rules with a bold title, a sentence naming the problem and recovery, and a Reintentar outline button; the 429 version counts down "Podrás preguntar de nuevo en N s." with Reintentar disabled until zero; offline uses single rules. An unknown or disabled key gets a self-contained Cerámica íbera status page (clay band, painted seal, no site data): "El asistente no está disponible en este sitio" plus a help line for the page owner. The same shell answers a rate-limited frame with 429: "Hay muchas solicitudes en este momento" / "Vuelve a intentarlo en N segundos.".

**Focus.** 2px ink outline with 2px offset everywhere (header text color on the header, `user_text` in the user bubble, wine on the input). In bubble mode Tab cycles inside the panel and Escape closes it.

**Motion.** One authored moment per surface, all inside `prefers-reduced-motion: no-preference`: new turns settle in 280ms (6px rise, `cubic-bezier(0.16, 1, 0.3, 1)`); the bubble panel rises 12px in 260ms; hovers fade backgrounds in 160ms. With reduced motion every animation is off.

**Admin workbench patterns.**
- *Top bar:* product name in Alegreya, "Sitio" select (Valores globales + every site) with a "+" Nuevo sitio button, tabs Apariencia · Funciones · Instalación (Instalación only for a site; active tab has a 3px wine underline), user menu; the painted band beneath; section links Inicio · Contenido · Usuarios · Registro.
- *Form plus live preview:* every edit re-renders the real widget App inside a same-origin iframe (debounced 150ms) with a sample conversation; no network.
- *Preset cards:* three radio cards with three color dots and a hint; the selected card has a 1.5px wine border.
- *Color grid:* for each of the nine keys a 34px swatch picker, the label with "Del estilo" or a "Restablecer" link, and a 96px mono hex field. A failing pair turns both fields to a 2px rust border and adds a rust-wash alert with the measured ratio ("contraste 2,16:1; el mínimo es 4,5:1") and a one-click "Usar #…" fix.
- *Save bar:* sticky at the bottom only while there are changes: "Cambios sin guardar · n ajustes", Descartar (ghost) and Guardar (primary). Guardar is disabled with the reason "Corrige el contraste de: …" only while the pending theme change fails an AA pair. If the stored theme already fails, other settings still save (only changed keys are sent) and Apariencia shows a non-blocking notice listing the failing pairs.
- *Tables* (Usuarios, Registro, Inicio): hairline rows on slip paper, 13px, mono for scopes and keys, before→after with the old value struck through; status pills (Activa, Bloqueada temporalmente, Desactivada).
- *Dialogs:* 520px slip-paper sheet over an ink scrim with labelled fields, hints and Cancelar/Crear sitio.
- *Feedback:* ink pill toasts; switches (44×26 track) for on/off settings; a dashed drop zone for PDF upload.

## Do's and Don'ts

### Do:
- **Do** change a preset by changing tokens and `html[data-preset]` rules only; the markup and behavior stay shared by all three.
- **Do** read every color from the nine `--c-*` tokens or their derivatives, so a site palette re-skins the motifs, the launcher and the admin preview at once.
- **Do** draw the band and the seal as line in the band paint (`--c-band`), never as raster textures or photographs.
- **Do** keep Enviar in the action color at rest; disable it only when sending is impossible (busy, offline, rate limited).
- **Do** keep all five text/ground pairs at 4.5:1 and show the measured ratio when one fails.
- **Do** use mono only for data: hex values, keys, code and field numbers.

### Don't:
- **Don't** add a second accent color or saturated decoration; state colors (rust, olive) appear only where they carry meaning in the admin.
- **Don't** put the painted band anywhere in the admin except the top bar and the login card.
- **Don't** use glyphs or emoji as icons; icons are stroked SVG (2px, round caps).
- **Don't** ship hard offset shadows, side stripes on rounded boxes, or gradient text.
- **Don't** render text in Cuaderno's survey-tape pink (#ff4f8b); it only fills, never writes.
