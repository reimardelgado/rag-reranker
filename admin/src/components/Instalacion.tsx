import { useEffect, useRef, useState } from "preact/hooks";
import type { AdminApi, Site, Snippets } from "../lib/api";
import { copyText } from "../lib/clipboard";
import { normalizeOrigin, originError } from "../lib/origins";
import { useLoad } from "../lib/useLoad";
import { Confirm, ErrorState, Icon, Skeleton, Switch, TabList, useToast } from "./ui";

type Mode = keyof Snippets;
const MODES: { id: Mode; label: string; hint: string }[] = [
  { id: "bubble", label: "Burbuja", hint: "Un botón flotante en la esquina abre el chat. Pega el código antes de </body>." },
  { id: "inline", label: "Incrustado", hint: "El chat ocupa un bloque de la página. Pega el código donde quieras que aparezca." },
  { id: "page", label: "Página completa", hint: "El chat ocupa toda la página. Úsalo en una página propia, por ejemplo /asistente." },
];
const MAX_ORIGINS = 20;

export function Instalacion({ api, site, onSite }: { api: AdminApi; site: Site; onSite: (site: Site) => void }) {
  return (
    <div class="form">
      <SnippetBlock api={api} site={site} />
      <OriginsBlock api={api} site={site} onSite={onSite} />
      <KeyBlock api={api} site={site} onSite={onSite} />
    </div>
  );
}

function SnippetBlock({ api, site }: { api: AdminApi; site: Site }) {
  const snippet = useLoad(() => api.snippet(site.id), [api, site.id, site.public_key]);
  const [mode, setMode] = useState<Mode>("bubble");
  const [copied, setCopied] = useState(false);
  const [copyError, setCopyError] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);

  const copy = async (text: string) => {
    const ok = await copyText(text);
    setCopied(ok);
    setCopyError(!ok);
    clearTimeout(timer.current);
    if (ok) timer.current = setTimeout(() => setCopied(false), 2500);
  };

  const current = MODES.find((m) => m.id === mode)!;
  return (
    <section class="block" aria-labelledby="snippet-title">
      <h3 id="snippet-title">Código para instalar</h3>
      {!site.enabled && (
        <p class="alert">
          <Icon name="alert" />
          <span>El sitio está desactivado: el código no mostrará el chat hasta que lo actives.</span>
        </p>
      )}
      <TabList
        label="Modo de instalación"
        items={MODES}
        selected={mode}
        onSelect={(id) => {
          setMode(id as Mode);
          setCopied(false);
        }}
        idPrefix="snippet"
        panelId="snippet-panel"
        class="subtabs"
      />
      <div role="tabpanel" id="snippet-panel" aria-labelledby={`snippet-${mode}`} class="snippet">
        <p class="hint">{current.hint}</p>
        {snippet.state.status === "loading" && <Skeleton lines={2} label="Cargando el código…" />}
        {snippet.state.status === "error" && <ErrorState message={snippet.state.error.message} onRetry={snippet.reload} />}
        {snippet.state.status === "ready" && (
          <>
            <pre class="code" tabIndex={0} aria-label={`Código: ${current.label}`}>
              <code>{snippet.state.data[mode]}</code>
            </pre>
            <div class="row">
              <button class="primary" type="button" onClick={() => copy(snippet.state.status === "ready" ? snippet.state.data[mode] : "")}>
                <Icon name={copied ? "check" : "copy"} />
                {copied ? "Copiado" : "Copiar"}
              </button>
              <span class="vh" role="status" aria-live="polite">
                {copied ? "Código copiado al portapapeles" : ""}
              </span>
              {copyError && (
                <span class="hint hint--error" role="alert">
                  No se pudo copiar. Selecciona el código y cópialo con Ctrl+C.
                </span>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}

function OriginsBlock({ api, site, onSite }: { api: AdminApi; site: Site; onSite: (s: Site) => void }) {
  const toast = useToast();
  const [origins, setOrigins] = useState<string[]>(site.allowed_origins);
  const [input, setInput] = useState("");
  const [inputError, setInputError] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => setOrigins(site.allowed_origins), [site.allowed_origins.join(" ")]);
  const dirty = origins.join(" ") !== site.allowed_origins.join(" ");

  const add = () => {
    const problem = originError(input);
    if (problem) return setInputError(problem);
    const value = normalizeOrigin(input);
    if (origins.includes(value)) return setInputError("Ese dominio ya está en la lista.");
    if (origins.length >= MAX_ORIGINS) return setInputError(`Como máximo ${MAX_ORIGINS} dominios.`);
    setOrigins([...origins, value]);
    setInput("");
    setInputError("");
  };

  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const detail = await api.patchSite(site.id, { origins });
      onSite(detail.site);
      toast("Dominios guardados");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <section class="block" aria-labelledby="origins-title">
      <h3 id="origins-title">Dominios permitidos</h3>
      <p class="hint">
        Sólo las páginas de estos dominios pueden mostrar el chat. Escribe el origen exacto, por ejemplo https://www.museo.es; www.museo.es y museo.es son distintos.
      </p>
      {origins.length === 0 ? (
        <p class="state state--empty">Sin dominios: el chat no se puede incrustar en ninguna página.</p>
      ) : (
        <ul class="origins">
          {origins.map((o) => (
            <li key={o}>
              <code>{o}</code>
              <button class="link-btn" type="button" aria-label={`Quitar ${o}`} onClick={() => setOrigins(origins.filter((x) => x !== o))}>
                Quitar
              </button>
            </li>
          ))}
        </ul>
      )}
      <form
        class="row"
        onSubmit={(e) => {
          e.preventDefault();
          add();
        }}
      >
        <label class="vh" for="origin-new">
          Nuevo dominio
        </label>
        <input
          class="in grow"
          id="origin-new"
          type="url"
          placeholder="https://www.ejemplo.es"
          value={input}
          aria-invalid={inputError ? "true" : undefined}
          aria-describedby={inputError ? "origin-error" : undefined}
          onInput={(e) => {
            setInput(e.currentTarget.value);
            setInputError("");
          }}
        />
        <button class="ghost" type="submit">
          <Icon name="plus" /> Añadir
        </button>
      </form>
      {inputError && (
        <p class="hint hint--error" id="origin-error" role="alert">
          {inputError}
        </p>
      )}
      {error && (
        <p class="form-error" role="alert">
          {error}
        </p>
      )}
      {dirty && (
        <div class="row">
          <button class="ghost" type="button" onClick={() => setOrigins(site.allowed_origins)} disabled={saving}>
            Descartar
          </button>
          <button class="primary" type="button" onClick={save} disabled={saving} aria-busy={saving}>
            {saving ? "Guardando…" : "Guardar dominios"}
          </button>
        </div>
      )}
    </section>
  );
}

function KeyBlock({ api, site, onSite }: { api: AdminApi; site: Site; onSite: (s: Site) => void }) {
  const toast = useToast();
  const [confirm, setConfirm] = useState<"rotate" | "disable" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const setEnabled = async (enabled: boolean) => {
    setBusy(true);
    setError("");
    try {
      const detail = await api.patchSite(site.id, { enabled });
      onSite(detail.site);
      toast(enabled ? "Sitio activado" : "Sitio desactivado");
    } catch (e) {
      setError((e as Error).message);
      throw e;
    } finally {
      setBusy(false);
    }
  };

  return (
    <section class="block" aria-labelledby="key-title">
      <h3 id="key-title">Clave y estado</h3>
      <div class="f">
        <span class="label">Clave pública</span>
        <code class="key">{site.public_key}</code>
        <span class="hint">No es secreta: identifica al sitio en el código de instalación.</span>
      </div>
      <div class="row">
        <button class="ghost ghost--danger" type="button" onClick={() => setConfirm("rotate")}>
          Generar clave nueva
        </button>
      </div>
      <Switch
        id="site-enabled"
        checked={site.enabled}
        disabled={busy}
        label="Sitio activo"
        describedBy="site-enabled-hint"
        onChange={(v) => (v ? setEnabled(true).catch(() => {}) : setConfirm("disable"))}
      />
      <p class="hint" id="site-enabled-hint">
        Un sitio desactivado no muestra el chat y sus conversaciones abiertas se cortan.
      </p>
      {error && (
        <p class="form-error" role="alert">
          {error}
        </p>
      )}
      {confirm === "rotate" && (
        <Confirm
          title="¿Generar una clave nueva?"
          danger
          confirmLabel="Generar clave nueva"
          busyLabel="Generando…"
          message={
            <>
              <p>La clave actual dejará de funcionar al momento y se cortarán las conversaciones abiertas en todas las páginas donde está instalado el chat.</p>
              <p>Después tendrás que copiar el código de instalación nuevo en esas páginas.</p>
            </>
          }
          onClose={() => setConfirm(null)}
          onConfirm={async () => {
            const next = await api.rotateKey(site.id);
            onSite(next);
            toast("Clave nueva generada. Actualiza el código en las páginas.");
          }}
        />
      )}
      {confirm === "disable" && (
        <Confirm
          title="¿Desactivar el sitio?"
          danger
          confirmLabel="Desactivar"
          busyLabel="Desactivando…"
          message={<p>El chat dejará de aparecer en las páginas de {site.name} y se cortarán sus conversaciones abiertas. Puedes volver a activarlo cuando quieras.</p>}
          onClose={() => setConfirm(null)}
          onConfirm={() => setEnabled(false)}
        />
      )}
    </section>
  );
}
