import type { AdminApi, AuditEntry } from "../lib/api";
import { formatDate, formatNumber, formatValue } from "../lib/format";
import { MODE_LABELS } from "../lib/settings";
import { useLoad } from "../lib/useLoad";
import { Empty, ErrorState, Skeleton } from "./ui";

export function Inicio({ api }: { api: AdminApi }) {
  const overview = useLoad(() => api.overview(), [api]);
  return (
    <div class="work work--full">
      <div class="head">
        <h1 class="page-title">Inicio</h1>
        {overview.state.status === "ready" && (
          <button class="ghost" type="button" onClick={overview.reload}>
            Actualizar
          </button>
        )}
      </div>
      {overview.state.status === "loading" && (
        <div class="cards">
          {[0, 1, 2, 3].map((i) => (
            <div class="card" key={i}>
              <Skeleton lines={2} />
            </div>
          ))}
        </div>
      )}
      {overview.state.status === "error" && <ErrorState message={overview.state.error.message} onRetry={overview.reload} />}
      {overview.state.status === "ready" && (
        <>
          <div class="cards">
            <section class="card" data-state={overview.state.data.health.ok === false ? "bad" : "ok"} aria-labelledby="c-health">
              <h2 id="c-health">Servicio</h2>
              <p class="card__value">{overview.state.data.health.ok === false ? "Con problemas" : "Funcionando"}</p>
              {typeof overview.state.data.health.llm_mode === "string" && (
                <p class="hint">Modelo: {String(overview.state.data.health.llm_mode)}{typeof overview.state.data.health.default_model === "string" ? ` · ${overview.state.data.health.default_model}` : ""}</p>
              )}
            </section>
            <section class="card" data-state={overview.state.data.bm25.ready === false ? "warn" : "ok"} aria-labelledby="c-bm25">
              <h2 id="c-bm25">Índice de documentos</h2>
              <p class="card__value num">{formatNumber(overview.state.data.bm25.docs_indexed)} fragmentos</p>
              <p class="hint">{overview.state.data.bm25.ready === false ? "Índice BM25 sin construir: reconstrúyelo en Contenido." : "Índice BM25 listo."}</p>
            </section>
            <section class="card" aria-labelledby="c-sites">
              <h2 id="c-sites">Sitios</h2>
              <p class="card__value num">
                {formatNumber(overview.state.data.sites.enabled)} activos de {formatNumber(overview.state.data.sites.total)}
              </p>
              <p class="hint">{overview.state.data.sites.total === 0 ? "Crea el primero con el botón + junto al selector." : "Elige uno en el selector para configurarlo."}</p>
            </section>
            <section class="card" aria-labelledby="c-web">
              <h2 id="c-web">Búsqueda en internet</h2>
              <p class="card__value">
                {MODE_LABELS[overview.state.data.web_search.mode] ?? overview.state.data.web_search.mode}
                {overview.state.data.web_search.shadow ? " · en sombra" : ""}
              </p>
              <p class="hint num">
                {overview.state.data.web_search.provider === "none" ? "Sin proveedor" : overview.state.data.web_search.provider} · hoy{" "}
                {formatNumber(overview.state.data.web_search.budget.day_count)} de {formatNumber(overview.state.data.web_search.budget.max_per_day)}
              </p>
            </section>
          </div>
          <section class="block" aria-labelledby="recent">
            <h2 id="recent" class="section-title">Cambios recientes</h2>
            {overview.state.data.audit.length === 0 ? (
              <Empty>Todavía no hay cambios registrados.</Empty>
            ) : (
              <AuditTable items={overview.state.data.audit} caption="Últimos cambios en la configuración" />
            )}
          </section>
        </>
      )}
    </div>
  );
}

export function AuditTable({ items, caption }: { items: AuditEntry[]; caption: string }) {
  return (
    <div class="table-wrap">
      <table class="table">
        <caption class="vh">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Fecha</th>
            <th scope="col">Usuario</th>
            <th scope="col">Ámbito</th>
            <th scope="col">Clave</th>
            <th scope="col">Antes → después</th>
          </tr>
        </thead>
        <tbody>
          {items.map((e) => (
            <tr key={e.id}>
              <td class="num nowrap">{formatDate(e.at)}</td>
              <td>{e.actor}</td>
              <td>
                <code>{e.scope === "global" ? "global" : e.scope}</code>
              </td>
              <td>
                <code>{e.key}</code>
              </td>
              <td class="change">
                <span class="change__old">{formatValue(e.old_value)}</span>
                <span aria-label="pasa a"> → </span>
                <span class="change__new">{formatValue(e.new_value)}</span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
