import { useEffect, useRef, useState } from "preact/hooks";
import type { AdminApi, Me, Site } from "../lib/api";
import { parseRoute, routeHash } from "../lib/route";
import type { Route, Section, Tab } from "../lib/route";
import { Contenido } from "./Contenido";
import { Inicio } from "./Inicio";
import { NuevoSitio } from "./NuevoSitio";
import { PasswordDialog } from "./PasswordDialog";
import { Registro } from "./Registro";
import { Usuarios } from "./Usuarios";
import { Workbench } from "./Workbench";
import { Icon, TabList, useToast } from "./ui";

const SECTIONS: { id: Section; label: string }[] = [
  { id: "inicio", label: "Inicio" },
  { id: "contenido", label: "Contenido" },
  { id: "usuarios", label: "Usuarios" },
  { id: "registro", label: "Registro" },
];
const LEAVE = "Hay cambios sin guardar. ¿Salir sin guardarlos?";

export function Shell({ api, me, onLogout }: { api: AdminApi; me: Me; onLogout: () => void }) {
  const toast = useToast();
  const [route, setRoute] = useState<Route>(() => parseRoute(location.hash));
  const [sites, setSites] = useState<Site[] | null>(null);
  const [lastSite, setLastSite] = useState<string>("global");
  const [dialog, setDialog] = useState<"site" | "password" | null>(null);
  const [menu, setMenu] = useState(false);
  const dirty = useRef(false);
  const menuRef = useRef<HTMLDivElement>(null);

  const loadSites = () =>
    api.listSites().then(setSites, (e: Error) => {
      setSites([]);
      toast("No se pudo cargar la lista de sitios: " + e.message, "error");
    });

  useEffect(() => {
    loadSites();
    const onHash = () => setRoute(parseRoute(location.hash));
    const onUnload = (e: BeforeUnloadEvent) => {
      if (dirty.current) e.preventDefault();
    };
    window.addEventListener("hashchange", onHash);
    window.addEventListener("beforeunload", onUnload);
    return () => {
      window.removeEventListener("hashchange", onHash);
      window.removeEventListener("beforeunload", onUnload);
    };
  }, []);

  useEffect(() => {
    if (route.kind === "site") setLastSite(route.id);
    else if (route.kind === "global") setLastSite("global");
  }, [route]);

  const go = (next: Route) => {
    const sameScope =
      (next.kind === "global" && route.kind === "global") ||
      (next.kind === "site" && route.kind === "site" && next.id === route.id);
    if (dirty.current && !sameScope && !window.confirm(LEAVE)) return;
    if (!sameScope) dirty.current = false;
    const hash = routeHash(next);
    if (location.hash !== hash) history.pushState(null, "", hash);
    setRoute(next);
  };

  const scopeValue = route.kind === "site" ? route.id : route.kind === "global" ? "global" : lastSite;
  const selectScope = (value: string) => {
    const tab: Tab = route.kind === "section" ? "apariencia" : route.tab;
    if (value === "global") go({ kind: "global", tab: tab === "instalacion" ? "apariencia" : tab });
    else go({ kind: "site", id: value, tab });
  };
  const tabs = [
    { id: "apariencia", label: "Apariencia" },
    { id: "funciones", label: "Funciones" },
    ...(scopeValue === "global" ? [] : [{ id: "instalacion", label: "Instalación" }]),
  ];
  const selectedTab = route.kind === "section" ? "" : route.tab;

  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setMenu(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [menu]);

  return (
    <div class="app">
      <a class="skip" href="#main">
        Saltar al contenido
      </a>
      <header class="bar">
        <div class="bar__row">
          <p class="brand">Asistente Íbero UJA</p>
          <div class="site">
            <label for="site-select">Sitio</label>
            <select id="site-select" value={scopeValue} onChange={(e) => selectScope(e.currentTarget.value)} disabled={sites === null}>
              <option value="global">Valores globales</option>
              {(sites ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.id}
                  {s.enabled ? "" : " (desactivado)"}
                </option>
              ))}
            </select>
            <button class="icon-btn icon-btn--bar" type="button" onClick={() => setDialog("site")} aria-label="Nuevo sitio" title="Nuevo sitio">
              <Icon name="plus" />
            </button>
          </div>
          <TabList
            label="Ajustes del sitio"
            items={tabs}
            selected={selectedTab}
            onSelect={(id) =>
              go(
                scopeValue === "global"
                  ? { kind: "global", tab: id === "funciones" ? "funciones" : "apariencia" }
                  : { kind: "site", id: scopeValue, tab: id as Tab },
              )
            }
            idPrefix="tab"
            panelId="workbench-panel"
            class="tabs"
          />
          <div class="user" ref={menuRef}>
            <button
              class="user__btn"
              type="button"
              aria-haspopup="true"
              aria-expanded={menu ? "true" : "false"}
              aria-controls="user-menu"
              onClick={() => setMenu((m) => !m)}
              onKeyDown={(e) => e.key === "Escape" && setMenu(false)}
            >
              {me.username} <Icon name="chevron" size={16} />
            </button>
            {menu && (
              <ul id="user-menu" class="menu" onKeyDown={(e) => e.key === "Escape" && setMenu(false)}>
                <li>
                  <button
                    type="button"
                    onClick={() => {
                      setMenu(false);
                      setDialog("password");
                    }}
                  >
                    Cambiar contraseña
                  </button>
                </li>
                <li>
                  <button
                    type="button"
                    onClick={() => {
                      if (dirty.current && !window.confirm(LEAVE)) return;
                      setMenu(false);
                      onLogout();
                    }}
                  >
                    Salir
                  </button>
                </li>
              </ul>
            )}
          </div>
        </div>
        <div class="band" aria-hidden="true" />
        <nav class="sections" aria-label="Secciones">
          {SECTIONS.map((s) => (
            <a
              key={s.id}
              href={"#/" + s.id}
              aria-current={route.kind === "section" && route.section === s.id ? "page" : undefined}
              onClick={(e) => {
                e.preventDefault();
                go({ kind: "section", section: s.id });
              }}
            >
              {s.label}
            </a>
          ))}
        </nav>
      </header>

      <main id="main" tabIndex={-1}>
        {route.kind === "section" && route.section === "inicio" && <Inicio api={api} />}
        {route.kind === "section" && route.section === "contenido" && <Contenido api={api} />}
        {route.kind === "section" && route.section === "usuarios" && <Usuarios api={api} me={me} />}
        {route.kind === "section" && route.section === "registro" && <Registro api={api} sites={sites ?? []} />}
        {route.kind !== "section" && (
          <Workbench
            api={api}
            scope={route.kind === "global" ? { kind: "global" } : { kind: "site", id: route.id }}
            tab={route.tab}
            onDirtyChange={(d) => (dirty.current = d)}
            onSiteChanged={loadSites}
          />
        )}
      </main>

      {dialog === "site" && (
        <NuevoSitio
          api={api}
          onClose={() => setDialog(null)}
          onCreated={(site) => {
            setDialog(null);
            loadSites();
            toast(`Sitio «${site.name}» creado. Copia su código de instalación.`);
            go({ kind: "site", id: site.id, tab: "instalacion" });
          }}
        />
      )}
      {dialog === "password" && <PasswordDialog api={api} onClose={() => setDialog(null)} />}
    </div>
  );
}
