import { useEffect, useMemo, useRef, useState } from "preact/hooks";
import type { AdminApi, SettingsMap, SiteDetail } from "../lib/api";
import { COLOR_LABELS, aaWarnings } from "../lib/aa";
import type { AaWarning } from "../lib/aa";
import { changedKeys, diff } from "../lib/draft";
import type { Values } from "../lib/draft";
import { APPEARANCE_KEYS, baseValues, cleanValues, publicConfig } from "../lib/settings";
import type { Scope, ThemeValue } from "../lib/settings";
import type { Tab } from "../lib/route";
import { useLoad } from "../lib/useLoad";
import { Apariencia } from "./Apariencia";
import { Funciones } from "./Funciones";
import { Instalacion } from "./Instalacion";
import { Preview } from "./Preview";
import { ErrorState, Icon, Skeleton, useToast } from "./ui";

interface Loaded {
  global: SettingsMap;
  detail?: SiteDetail;
}

export interface WorkbenchProps {
  api: AdminApi;
  scope: Scope;
  tab: Tab;
  onDirtyChange?: (dirty: boolean) => void;
  onSiteChanged?: () => void;
}

const TITLES: Record<Tab, string> = { apariencia: "Apariencia", funciones: "Funciones", instalacion: "Instalación" };

export function Workbench({ api, scope, tab, onDirtyChange, onSiteChanged }: WorkbenchProps) {
  const scopeKey = scope.kind === "site" ? "site:" + scope.id : "global";
  const load = useLoad<Loaded>(async () => {
    if (scope.kind === "global") return { global: await api.getSettings() };
    const [global, detail] = await Promise.all([api.getSettings(), api.getSite(scope.id)]);
    return { global, detail };
  }, [api, scopeKey]);

  if (load.state.status === "loading") {
    return (
      <div class="layout">
        <div class="work">
          <Skeleton lines={8} label="Cargando ajustes…" />
        </div>
        <aside class="stage" aria-label="Vista previa del chat">
          <Skeleton lines={4} label="Preparando la vista previa…" />
        </aside>
      </div>
    );
  }
  if (load.state.status === "error") {
    return (
      <div class="work work--full">
        <ErrorState message={load.state.error.message} onRetry={load.reload} />
      </div>
    );
  }
  return (
    <Editor
      key={scopeKey}
      api={api}
      scope={scope}
      tab={tab}
      loaded={load.state.data}
      onLoaded={load.set}
      onDirtyChange={onDirtyChange}
      onSiteChanged={onSiteChanged}
    />
  );
}

function pairList(warnings: AaWarning[]): string {
  return warnings.map((w) => `${COLOR_LABELS[w.fg]} sobre ${COLOR_LABELS[w.bg]}`).join(", ");
}

function Editor(props: WorkbenchProps & { loaded: Loaded; onLoaded: (l: Loaded) => void }) {
  const { api, scope, tab, loaded } = props;
  const toast = useToast();
  const base = useMemo(() => cleanValues(baseValues(scope, loaded.global, loaded.detail)), [loaded]);
  const [draft, setDraft] = useState<Values>(base);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [serverCheck, setServerCheck] = useState("");
  const [drawer, setDrawer] = useState(false);
  const checkTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);

  useEffect(() => setDraft(base), [base]);

  const clean = cleanValues(draft);
  const changed = changedKeys(base, clean);
  const dirty = changed.length > 0;
  useEffect(() => props.onDirtyChange?.(dirty), [dirty]);
  useEffect(() => () => props.onDirtyChange?.(false), []);

  const update = (key: string, value: unknown) => {
    setDraft((d) => ({ ...d, [key]: value }));
    setSaveError("");
  };

  const theme = draft["site.theme"] as ThemeValue;
  const warnings = aaWarnings(theme);
  const storedWarnings = useMemo(() => aaWarnings(base["site.theme"] as ThemeValue), [base]);
  const config = publicConfig(draft);
  // Client-side AA gate: Guardar stays disabled while the theme is part of the
  // pending changes and a pair fails. A stored theme that already fails does
  // not block unrelated settings: only changed keys are sent, never the theme.
  // The server still validates every save and remains authoritative.
  const themeDirty = changed.includes("site.theme");
  const blocked =
    themeDirty && warnings.length > 0
      ? `Corrige el contraste de: ${pairList(warnings)}.`
      : "";

  // Server-side check of the appearance draft, only on blur (no keystrokes).
  const validateOnServer = () => {
    if (scope.kind !== "site") return;
    clearTimeout(checkTimer.current);
    checkTimer.current = setTimeout(() => {
      if (!APPEARANCE_KEYS.some((k) => changed.includes(k))) {
        setServerCheck("");
        return;
      }
      const c = publicConfig(draft);
      api
        .previewConfig(scope.id, {
          display_name: c.display_name,
          greeting: c.greeting,
          suggestions: c.suggestions,
          tone: c.tone,
          theme: c.theme,
        })
        .then(
          () => setServerCheck(""),
          (error) => setServerCheck((error as { status?: number }).status === 422 ? (error as Error).message : ""),
        );
    }, 250);
  };
  useEffect(() => () => clearTimeout(checkTimer.current), []);

  const save = async () => {
    if (!dirty || saving || blocked) return;
    setSaving(true);
    setSaveError("");
    const changes = diff(base, clean);
    try {
      if (scope.kind === "site") {
        const detail = await api.patchSite(scope.id, { settings: changes });
        props.onLoaded({ global: loaded.global, detail });
      } else {
        const global = await api.patchSettings(changes);
        props.onLoaded({ global });
      }
      setServerCheck("");
      toast("Cambios guardados");
    } catch (error) {
      setSaveError((error as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const discard = () => {
    setDraft(base);
    setSaveError("");
    setServerCheck("");
  };

  const editable = tab !== "instalacion" || scope.kind === "global";
  const title = scope.kind === "global" ? `${TITLES[tab]} · valores globales` : TITLES[tab];

  return (
    <div class="layout" data-drawer={drawer ? "open" : "closed"}>
      <div class="work" role="tabpanel" id="workbench-panel" aria-labelledby={`tab-${tab}`}>
        <div class="head">
          <h1 id="pg" class="page-title">{title}</h1>
          {scope.kind === "site" && loaded.detail && <span class="site-id">{loaded.detail.site.name}</span>}
        </div>
        {tab === "apariencia" && (
          <Apariencia
            draft={draft}
            update={update}
            warnings={warnings}
            storedNotice={
              storedWarnings.length > 0
                ? `Los colores guardados no tienen contraste suficiente en: ${pairList(storedWarnings)}. ` +
                  "Puedes guardar otros ajustes; los colores sólo se guardarán cuando cumplan el mínimo de 4,5:1."
                : ""
            }
            serverError={serverCheck}
            onBlurCheck={validateOnServer}
          />
        )}
        {tab === "funciones" && <Funciones api={api} scope={scope} draft={draft} update={update} global={loaded.global} />}
        {tab === "instalacion" && scope.kind === "site" && loaded.detail && (
          <Instalacion
            api={api}
            site={loaded.detail.site}
            onSite={(site) => {
              props.onLoaded({ global: loaded.global, detail: { ...loaded.detail!, site } });
              props.onSiteChanged?.();
            }}
          />
        )}
        {editable && (dirty || saveError) && (
          <div class="savebar" role="region" aria-label="Cambios sin guardar">
            <p>
              <b>Cambios sin guardar</b>
              <span class="savebar__count">
                {changed.length === 1 ? " · 1 ajuste" : ` · ${changed.length} ajustes`}
              </span>
            </p>
            {saveError && (
              <p class="save-error" role="alert">
                <Icon name="alert" />
                <span>{saveError}</span>
              </p>
            )}
            <div class="savebar__actions">
              {blocked && (
                <p id="save-blocked" class="save-blocked" aria-live="polite">
                  {blocked}
                </p>
              )}
              <button class="ghost" type="button" onClick={discard} disabled={saving}>
                Descartar
              </button>
              <button
                class="primary"
                type="button"
                onClick={save}
                disabled={saving || !dirty || !!blocked}
                aria-busy={saving}
                aria-describedby={blocked ? "save-blocked" : undefined}
              >
                {saving ? "Guardando…" : "Guardar"}
              </button>
            </div>
          </div>
        )}
      </div>
      <button
        class="drawer-toggle"
        type="button"
        aria-expanded={drawer ? "true" : "false"}
        aria-controls="stage"
        onClick={() => setDrawer((d) => !d)}
      >
        <Icon name={drawer ? "close" : "eye"} />
        {drawer ? "Cerrar vista previa" : "Vista previa"}
      </button>
      <aside class="stage" id="stage" aria-label="Vista previa del chat">
        <p class="stage__note">
          <b>Vista previa</b> · conversación de ejemplo
          {warnings.length > 0 && " · los pares sin contraste suficiente se ven con los colores del estilo, como en el widget publicado"}
        </p>
        <div class="stage__chat">
          <Preview config={config} />
        </div>
      </aside>
    </div>
  );
}
