import { useState } from "preact/hooks";
import type { AdminApi, Site } from "../lib/api";
import { useLoad } from "../lib/useLoad";
import { AuditTable } from "./Inicio";
import { Empty, ErrorState, Skeleton } from "./ui";

const PAGE = 25;

export function Registro({ api, sites }: { api: AdminApi; sites: Site[] }) {
  const [offset, setOffset] = useState(0);
  const [scope, setScope] = useState("");
  const page = useLoad(() => api.audit({ limit: PAGE, offset, scope: scope || undefined }), [api, offset, scope]);
  const items = page.state.status === "ready" ? page.state.data.items : [];
  return (
    <div class="work work--full">
      <div class="head">
        <h1 class="page-title">Registro de cambios</h1>
        <div class="f f--inline">
          <label for="audit-scope">Ámbito</label>
          <select
            id="audit-scope"
            value={scope}
            onChange={(e) => {
              setScope(e.currentTarget.value);
              setOffset(0);
            }}
          >
            <option value="">Todos</option>
            <option value="global">Valores globales</option>
            {sites.map((s) => (
              <option key={s.id} value={`site:${s.id}`}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
      </div>
      {page.state.status === "loading" && <Skeleton lines={8} label="Cargando el registro…" />}
      {page.state.status === "error" && <ErrorState message={page.state.error.message} onRetry={page.reload} />}
      {page.state.status === "ready" &&
        (items.length === 0 ? (
          <Empty>{offset > 0 ? "No hay más cambios." : "No hay cambios registrados en este ámbito."}</Empty>
        ) : (
          <AuditTable items={items} caption="Registro de cambios" />
        ))}
      <nav class="pager" aria-label="Páginas del registro">
        <button class="ghost" type="button" disabled={offset === 0 || page.state.status === "loading"} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
          Anterior
        </button>
        <span class="hint num" aria-live="polite">
          {items.length > 0 ? `${offset + 1}–${offset + items.length}` : ""}
        </span>
        <button class="ghost" type="button" disabled={items.length < PAGE || page.state.status === "loading"} onClick={() => setOffset(offset + PAGE)}>
          Siguiente
        </button>
      </nav>
    </div>
  );
}
