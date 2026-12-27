export type Tab = "apariencia" | "funciones" | "instalacion";
export type Section = "inicio" | "contenido" | "usuarios" | "registro";

export type Route =
  | { kind: "section"; section: Section }
  | { kind: "global"; tab: Exclude<Tab, "instalacion"> }
  | { kind: "site"; id: string; tab: Tab };

const SECTIONS: Section[] = ["inicio", "contenido", "usuarios", "registro"];
const TABS: Tab[] = ["apariencia", "funciones", "instalacion"];

export function parseRoute(hash: string): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "global") {
    const tab = parts[1] === "funciones" ? "funciones" : "apariencia";
    return { kind: "global", tab };
  }
  if (parts[0] === "sitio" && parts[1]) {
    const tab = TABS.includes(parts[2] as Tab) ? (parts[2] as Tab) : "apariencia";
    return { kind: "site", id: parts[1], tab };
  }
  if (SECTIONS.includes(parts[0] as Section)) return { kind: "section", section: parts[0] as Section };
  return { kind: "section", section: "inicio" };
}

export function routeHash(route: Route): string {
  if (route.kind === "section") return "#/" + route.section;
  if (route.kind === "global") return "#/global/" + route.tab;
  return "#/sitio/" + encodeURIComponent(route.id) + "/" + route.tab;
}
