import type { AdminApi, SettingsMap } from "../lib/api";
import type { Values } from "../lib/draft";
import { formatNumber } from "../lib/format";
import { MODE_LABELS, SOURCES_LABELS } from "../lib/settings";
import type { Scope } from "../lib/settings";
import { useLoad } from "../lib/useLoad";
import { Skeleton, Switch } from "./ui";

export interface FuncionesProps {
  api: AdminApi;
  scope: Scope;
  draft: Values;
  update: (key: string, value: unknown) => void;
  global: SettingsMap;
}

export function Funciones({ api, scope, draft, update, global }: FuncionesProps) {
  const overview = useLoad(() => api.overview(), [api]);
  const isGlobal = scope.kind === "global";
  const globalMode = String(global["web_search.mode"]?.value ?? "off");
  const enabled = draft["web_search.enabled"] !== false;
  const rate = draft["rate_limit.per_minute"];
  const rateNumber = typeof rate === "number" ? rate : Number(rate);
  const rateError = !Number.isInteger(rateNumber) || rateNumber < 1 || rateNumber > 120 ? "Escribe un número entero entre 1 y 120." : "";

  return (
    <form class="form" onSubmit={(e) => e.preventDefault()} aria-labelledby="pg">
      <fieldset>
        <legend>Búsqueda en internet</legend>
        <Switch
          id="web-enabled"
          big
          checked={enabled}
          onChange={(v) => update("web_search.enabled", v)}
          label={isGlobal ? "Permitir la búsqueda en internet en los sitios" : "Permitir la búsqueda en internet en este sitio"}
          describedBy="web-enabled-hint"
        />
        <p class="hint" id="web-enabled-hint">
          {isGlobal
            ? "Es el valor por defecto de los sitios nuevos y de los que no lo cambian. El modo de abajo manda sobre todos: si está «Desactivada», ningún sitio busca en internet."
            : `Este ajuste sólo puede restringir la búsqueda global, nunca ampliarla. Ahora el modo global es «${MODE_LABELS[globalMode] ?? globalMode}»${globalMode === "off" ? ": este sitio no buscará en internet aunque lo actives." : "."}`}
        </p>

        {isGlobal && (
          <>
            <div class="f f--narrow">
              <label for="web-mode">Cuándo buscar</label>
              <select
                id="web-mode"
                value={String(draft["web_search.mode"] ?? "off")}
                onChange={(e) => update("web_search.mode", e.currentTarget.value)}
                aria-describedby="web-mode-hint"
              >
                <option value="fallback">{MODE_LABELS.fallback}</option>
                <option value="always">{MODE_LABELS.always}</option>
                <option value="off">{MODE_LABELS.off}</option>
              </select>
              <span class="hint" id="web-mode-hint">
                «Sólo si faltan documentos» busca fuera cuando el fondo documental no alcanza para responder. «Siempre» añade resultados de internet a cada respuesta.
              </span>
            </div>
            <label class="check">
              <input
                type="checkbox"
                checked={draft["web_search.shadow"] === true}
                onChange={(e) => update("web_search.shadow", e.currentTarget.checked)}
                aria-describedby="web-shadow-hint"
              />
              Modo sombra
            </label>
            <p class="hint" id="web-shadow-hint">
              El asistente decide cuándo buscaría en internet y lo anota en el registro del servidor, pero no busca ni cambia las respuestas. Sirve para probar el modo antes de activarlo.
            </p>
          </>
        )}

        <div class="facts" aria-live="polite">
          {overview.state.status === "loading" && <Skeleton lines={1} label="Cargando proveedor y presupuesto…" />}
          {overview.state.status === "error" && (
            <p class="hint">
              No se pudo leer el proveedor y el presupuesto.{" "}
              <button class="link-btn" type="button" onClick={overview.reload}>
                Reintentar
              </button>
            </p>
          )}
          {overview.state.status === "ready" && (
            <dl class="facts__list">
              <div>
                <dt>Proveedor</dt>
                <dd>{overview.state.data.web_search.provider === "none" ? "Ninguno configurado" : overview.state.data.web_search.provider}</dd>
              </div>
              <div>
                <dt>Hoy</dt>
                <dd class="num">
                  {formatNumber(overview.state.data.web_search.budget.day_count)} de{" "}
                  {formatNumber(overview.state.data.web_search.budget.max_per_day)} búsquedas
                </dd>
              </div>
              <div>
                <dt>Este mes</dt>
                <dd class="num">
                  {formatNumber(overview.state.data.web_search.budget.month_count)} de{" "}
                  {formatNumber(overview.state.data.web_search.budget.max_per_month)} búsquedas
                </dd>
              </div>
            </dl>
          )}
        </div>
      </fieldset>

      <fieldset>
        <legend>Mostrar fuentes</legend>
        <div class="segmented" role="radiogroup" aria-label="Mostrar fuentes">
          {(["hidden", "list", "collapsed"] as const).map((v) => (
            <label class="choice" key={v}>
              <input
                type="radio"
                name="sources"
                checked={draft["chat.sources_display"] === v}
                onChange={() => update("chat.sources_display", v)}
              />
              {SOURCES_LABELS[v]}
            </label>
          ))}
        </div>
        <p class="hint">
          Cómo ve la persona usuaria los documentos de cada respuesta: ocultos, en una lista al final o plegados tras «Fuentes (n)».
        </p>
      </fieldset>

      <fieldset>
        <legend>Límite de preguntas</legend>
        <div class="f f--narrow">
          <label for="rate-limit">Preguntas por minuto (por persona)</label>
          <input
            class="in num"
            id="rate-limit"
            type="number"
            min={1}
            max={120}
            step={1}
            inputMode="numeric"
            value={String(rate ?? "")}
            aria-invalid={rateError ? "true" : undefined}
            aria-describedby="rate-hint"
            onInput={(e) => {
              const raw = e.currentTarget.value;
              update("rate_limit.per_minute", raw === "" ? "" : Number(raw));
            }}
          />
          <span class={rateError ? "hint hint--error" : "hint"} id="rate-hint">
            {rateError || "Entre 1 y 120. Al superarlo, el chat pide esperar unos segundos."}
          </span>
        </div>
      </fieldset>
    </form>
  );
}
