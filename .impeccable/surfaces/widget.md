---
version: 1
slug: "widget"
primary_target: "widget"
related_targets: []
---

# Surface brief: chat widget (Asistente Íbero UJA)

- Scope: embeddable chat panel (floating bubble, inline block, full page), v1 text only. Mode: operate.
- Audience/job: public visitors, students/researchers, institutional staff ask questions and get answers grounded in the UJA archaeology research group's documents.
- Constraints: iframe-isolated; AA contrast; keyboard and screen reader; prefers-reduced-motion; mobile full-screen panel; tone per site (tú/usted).
- Presets (user decision): default "Cerámica íbera" (preset `ceramica`); admins can switch per site to "Cuaderno de excavación" (`cuaderno`) or "Lo habitual" (`habitual`). Presets share markup and behavior; they differ only through design tokens.

## Direction contract

THESIS: The chat as an Iberian painted vessel: clay ground, wine-red painted bands. It refuses the blue-and-white support-chat default.
OWN-WORLD: Fired-clay ground #D9B48F and pale slip #F2E6D6, iron-oxide wine #6B2A1E for paint and actions, kiln-black ink #1E1712; concentric-semicircle and band motifs drawn as painted line, never as photographs or texture images.
STORY: The visitor sees who answers and what it knows, taps a suggested question or types, reads a streamed answer and opens its sources to check them.
FIRST VIEWPORT: Header band with painted concentric semicircles, name and close; greeting plus 3 suggested-question chips; message area; input with wine-red Enviar at the bottom; provenance footer line.
FORM: Grounded candidate "Cerámica íbera" (pick card), ordered-list position 1; seed:8f9a57427f561a70
FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
