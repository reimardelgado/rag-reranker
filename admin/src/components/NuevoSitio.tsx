import { useState } from "preact/hooks";
import type { AdminApi, Site } from "../lib/api";
import { normalizeOrigin, originError } from "../lib/origins";
import { Modal } from "./ui";

const ID = /^[a-z0-9][a-z0-9-]{0,62}$/;

export function NuevoSitio({ api, onClose, onCreated }: { api: AdminApi; onClose: () => void; onCreated: (s: Site) => void }) {
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const [origins, setOrigins] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event: Event) => {
    event.preventDefault();
    const found: Record<string, string> = {};
    if (!ID.test(id)) found.id = "Usa minúsculas, números y guiones; empieza por letra o número (máximo 63).";
    if (!name.trim() || name.trim().length > 100) found.name = "Escribe un nombre de 1 a 100 caracteres.";
    const list = origins.split(/[\s,]+/).filter(Boolean);
    const bad = list.map((o) => [o, originError(o)] as const).find(([, e]) => e);
    if (bad) found.origins = `${bad[0]}: ${bad[1]}`;
    else if (list.length > 20) found.origins = "Como máximo 20 dominios.";
    setErrors(found);
    if (Object.keys(found).length) return;
    setBusy(true);
    setError("");
    try {
      onCreated(await api.createSite({ id, name: name.trim(), origins: [...new Set(list.map(normalizeOrigin))] }));
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Modal title="Nuevo sitio" onClose={onClose}>
      <form onSubmit={submit} noValidate class="dialog__body">
        <div class="f">
          <label for="new-id">Identificador</label>
          <input
            class="in mono"
            id="new-id"
            data-autofocus
            value={id}
            maxLength={63}
            autocomplete="off"
            spellcheck={false}
            placeholder="museo-jaen"
            aria-invalid={errors.id ? "true" : undefined}
            aria-describedby="new-id-hint"
            onInput={(e) => setId(e.currentTarget.value.toLowerCase())}
          />
          <span class={errors.id ? "hint hint--error" : "hint"} id="new-id-hint">
            {errors.id ?? "No se puede cambiar después. Ejemplo: museo-jaen."}
          </span>
        </div>
        <div class="f">
          <label for="new-name">Nombre</label>
          <input
            class="in"
            id="new-name"
            value={name}
            maxLength={100}
            placeholder="Museo Íbero de Jaén"
            aria-invalid={errors.name ? "true" : undefined}
            aria-describedby={errors.name ? "new-name-hint" : undefined}
            onInput={(e) => setName(e.currentTarget.value)}
          />
          {errors.name && (
            <span class="hint hint--error" id="new-name-hint">
              {errors.name}
            </span>
          )}
        </div>
        <div class="f">
          <label for="new-origins">Dominios permitidos</label>
          <textarea
            id="new-origins"
            value={origins}
            placeholder={"https://www.museo.es\nhttps://museo.es"}
            aria-invalid={errors.origins ? "true" : undefined}
            aria-describedby="new-origins-hint"
            onInput={(e) => setOrigins(e.currentTarget.value)}
          />
          <span class={errors.origins ? "hint hint--error" : "hint"} id="new-origins-hint">
            {errors.origins ?? "Uno por línea. Puedes añadirlos más tarde en Instalación."}
          </span>
        </div>
        {error && (
          <p class="form-error" role="alert">
            {error}
          </p>
        )}
        <div class="dialog__actions">
          <button class="ghost" type="button" onClick={onClose}>
            Cancelar
          </button>
          <button class="primary" type="submit" disabled={busy} aria-busy={busy}>
            {busy ? "Creando…" : "Crear sitio"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
