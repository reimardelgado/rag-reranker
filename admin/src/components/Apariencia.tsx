import { useEffect, useState } from "preact/hooks";
import { PRESETS } from "@widget/lib/theme";
import type { ColorKey, PresetName } from "@widget/lib/theme";
import { COLOR_KEYS, COLOR_LABELS, effectiveColors, isHex } from "../lib/aa";
import type { AaWarning } from "../lib/aa";
import type { Values } from "../lib/draft";
import { MAX_SUGGESTIONS } from "../lib/settings";
import type { ThemeValue } from "../lib/settings";
import { Icon } from "./ui";

const PRESET_CARDS: { id: PresetName; label: string; hint: string }[] = [
  { id: "ceramica", label: "Cerámica íbera", hint: "Predeterminado" },
  { id: "cuaderno", label: "Cuaderno de excavación", hint: "Papel y cinta" },
  { id: "habitual", label: "Lo habitual", hint: "Neutro" },
];

export interface AparienciaProps {
  draft: Values;
  update: (key: string, value: unknown) => void;
  warnings: AaWarning[];
  /** Non-blocking: the stored theme already fails AA (empty when it passes). */
  storedNotice?: string;
  serverError: string;
  onBlurCheck: () => void;
}

export function Apariencia({ draft, update, warnings, storedNotice = "", serverError, onBlurCheck }: AparienciaProps) {
  const theme = draft["site.theme"] as ThemeValue;
  const colors = effectiveColors(theme);
  const setTheme = (patch: Partial<ThemeValue>) => update("site.theme", { ...theme, ...patch });
  const setColor = (key: ColorKey, value: string | null) => {
    const next = { ...theme.colors };
    if (value === null) delete next[key];
    else next[key] = value.toLowerCase();
    setTheme({ colors: next });
  };
  const failing = new Set<ColorKey>();
  for (const w of warnings) {
    if (theme.colors[w.fg]) failing.add(w.fg);
    if (theme.colors[w.bg]) failing.add(w.bg);
  }
  const suggestions = (draft["site.suggestions"] as string[]) ?? [];
  const logo = theme.logo_url.trim();
  const logoError = logo !== "" && !/^https:\/\/[^\s]+$/i.test(logo) ? "El logo debe ser una dirección https://." : "";

  return (
    <form class="form" onSubmit={(e) => e.preventDefault()} onFocusOut={onBlurCheck} aria-labelledby="pg">
      <fieldset>
        <legend>Estilo base</legend>
        <div class="presets">
          {PRESET_CARDS.map((p) => {
            const c = PRESETS[p.id].colors;
            return (
              <label class="preset" key={p.id}>
                <input
                  type="radio"
                  name="preset"
                  value={p.id}
                  checked={theme.preset === p.id}
                  onChange={() => setTheme({ preset: p.id })}
                />
                <b>{p.label}</b>
                <small>
                  <i class="dot" style={{ background: c.header_bg }} />
                  <i class="dot" style={{ background: c.primary }} />
                  <i class="dot" style={{ background: c.background }} />
                  {p.hint}
                </small>
              </label>
            );
          })}
        </div>
      </fieldset>

      <fieldset>
        <legend>
          Colores <span class="legend-hint">· cambian sólo los que toques; el resto sigue al estilo base</span>
        </legend>
        {storedNotice && (
          <p class="stored-notice" id="aa-stored" role="status">
            {storedNotice}
          </p>
        )}
        <div class="colors">
          {COLOR_KEYS.map((key) => (
            <ColorRow
              key={key}
              colorKey={key}
              value={colors[key]}
              overridden={isHex(theme.colors[key])}
              invalid={failing.has(key)}
              onChange={(v) => setColor(key, v)}
              onReset={() => setColor(key, null)}
            />
          ))}
        </div>
        <div id="aa-warnings" aria-live="polite">
          {warnings.map((w) => (
            <p class="alert" key={w.fg + w.bg}>
              <Icon name="alert" />
              <span>
                {w.message} El servidor no lo guardará hasta corregirlo.
              </span>
              {w.suggestion && (
                <button type="button" onClick={() => setColor(w.fg, w.suggestion!)}>
                  Usar {w.suggestion}
                </button>
              )}
            </p>
          ))}
          {serverError && (
            <p class="alert server-error" role="alert">
              <Icon name="alert" />
              <span>{serverError}</span>
            </p>
          )}
        </div>
      </fieldset>

      <fieldset>
        <legend>Textos</legend>
        <div class="texts">
          <div>
            <div class="f">
              <label for="text-name">Nombre visible</label>
              <input
                class="in"
                id="text-name"
                maxLength={60}
                required
                value={draft["site.display_name"] as string}
                onInput={(e) => update("site.display_name", e.currentTarget.value)}
              />
            </div>
            <div class="f">
              <label for="text-greeting">Saludo</label>
              <textarea
                id="text-greeting"
                maxLength={300}
                aria-describedby="greeting-count"
                value={draft["site.greeting"] as string}
                onInput={(e) => update("site.greeting", e.currentTarget.value)}
              />
              <span class="hint" id="greeting-count">
                {(draft["site.greeting"] as string).length} de 300 caracteres
              </span>
            </div>
            <fieldset class="inline-group">
              <legend class="sublegend">Tono</legend>
              <label class="choice">
                <input type="radio" name="tone" checked={draft["site.tone"] !== "usted"} onChange={() => update("site.tone", "tu")} />
                Cercano (tú)
              </label>
              <label class="choice">
                <input type="radio" name="tone" checked={draft["site.tone"] === "usted"} onChange={() => update("site.tone", "usted")} />
                Formal (usted)
              </label>
            </fieldset>
          </div>
          <div>
            <fieldset class="f suggestions">
              <legend class="sublegend">Preguntas sugeridas (hasta {MAX_SUGGESTIONS})</legend>
              {suggestions.map((s, i) => (
                <div class="row" key={i}>
                  <input
                    class="in"
                    id={`suggestion-${i}`}
                    aria-label={`Pregunta ${i + 1}`}
                    maxLength={120}
                    value={s}
                    onInput={(e) => {
                      const next = [...suggestions];
                      next[i] = e.currentTarget.value;
                      update("site.suggestions", next);
                    }}
                  />
                  <button
                    class="icon-btn"
                    type="button"
                    aria-label={`Quitar la pregunta ${i + 1}`}
                    onClick={() => update("site.suggestions", suggestions.filter((_, j) => j !== i))}
                  >
                    <Icon name="close" />
                  </button>
                </div>
              ))}
              {suggestions.length < MAX_SUGGESTIONS ? (
                <button class="link-btn" type="button" onClick={() => update("site.suggestions", [...suggestions, ""])}>
                  <Icon name="plus" /> Añadir pregunta
                </button>
              ) : (
                <span class="hint">Has llegado al máximo de {MAX_SUGGESTIONS} preguntas.</span>
              )}
            </fieldset>
            <div class="f">
              <label for="text-logo">URL del logo</label>
              <input
                class="in"
                id="text-logo"
                type="url"
                inputMode="url"
                placeholder="https://"
                maxLength={500}
                aria-invalid={logoError ? "true" : undefined}
                aria-describedby="logo-hint"
                value={theme.logo_url}
                onInput={(e) => setTheme({ logo_url: e.currentTarget.value })}
              />
              <span class={logoError ? "hint hint--error" : "hint"} id="logo-hint">
                {logoError || "Opcional. Sin logo se usa el sello del estilo."}
              </span>
            </div>
            <div class="f">
              <label for="text-position">Posición de la burbuja</label>
              <select
                id="text-position"
                value={theme.position}
                onChange={(e) => setTheme({ position: e.currentTarget.value === "bottom-left" ? "bottom-left" : "bottom-right" })}
              >
                <option value="bottom-right">Abajo a la derecha</option>
                <option value="bottom-left">Abajo a la izquierda</option>
              </select>
            </div>
          </div>
        </div>
      </fieldset>
    </form>
  );
}

function ColorRow(props: {
  colorKey: ColorKey;
  value: string;
  overridden: boolean;
  invalid: boolean;
  onChange: (value: string) => void;
  onReset: () => void;
}) {
  const { colorKey: key } = props;
  const label = COLOR_LABELS[key];
  const [text, setText] = useState(props.value);
  useEffect(() => setText(props.value), [props.value]);
  const formatError = text.trim() !== "" && !isHex(text);
  const hintId = `color-${key}-hint`;
  return (
    <div class={props.invalid || formatError ? "color bad" : "color"}>
      <input
        class="sw"
        type="color"
        aria-label={`${label}: selector de color`}
        value={props.value}
        onInput={(e) => props.onChange(e.currentTarget.value)}
      />
      <div class="color__meta">
        <label for={`color-${key}`}>{label}</label>
        {props.overridden ? (
          <button class="link-btn link-btn--small" type="button" aria-label={`Restablecer ${label}`}
            onClick={(e) => {
              const doc = e.currentTarget.ownerDocument;
              props.onReset();
              // The button goes away once reset: keep focus on the field.
              setTimeout(() => doc.getElementById(`color-${key}`)?.focus(), 0);
            }}
          >
            Restablecer
          </button>
        ) : (
          <span class="hint hint--small">Del estilo</span>
        )}
      </div>
      <input
        class="in mono"
        id={`color-${key}`}
        value={text}
        maxLength={7}
        spellcheck={false}
        autocomplete="off"
        aria-invalid={props.invalid || formatError ? "true" : undefined}
        aria-describedby={formatError ? hintId : props.invalid ? "aa-warnings" : undefined}
        onInput={(e) => {
          const v = e.currentTarget.value.trim();
          setText(v);
          if (isHex(v)) props.onChange(v);
        }}
      />
      {formatError && (
        <span class="hint hint--error color__hint" id={hintId}>
          Usa el formato #RRGGBB.
        </span>
      )}
    </div>
  );
}
