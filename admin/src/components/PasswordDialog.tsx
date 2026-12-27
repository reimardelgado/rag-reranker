import { useState } from "preact/hooks";
import type { AdminApi } from "../lib/api";
import { MIN_PASSWORD, passwordStrength } from "../lib/password";
import { Modal, useToast } from "./ui";

export function PasswordDialog({ api, onClose }: { api: AdminApi; onClose: () => void }) {
  const toast = useToast();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const strength = passwordStrength(next);
  const mismatch = repeat !== "" && repeat !== next;

  const submit = async (event: Event) => {
    event.preventDefault();
    if (next.length < MIN_PASSWORD) return setError(`La contraseña nueva debe tener al menos ${MIN_PASSWORD} caracteres.`);
    if (next !== repeat) return setError("Las dos contraseñas nuevas no coinciden.");
    setBusy(true);
    setError("");
    try {
      await api.changePassword(current, next);
      toast("Contraseña cambiada");
      onClose();
    } catch (e) {
      setError((e as Error).message);
      setBusy(false);
    }
  };

  return (
    <Modal title="Cambiar contraseña" onClose={onClose}>
      <form onSubmit={submit} noValidate class="dialog__body">
        <div class="f">
          <label for="pw-current">Contraseña actual</label>
          <input class="in" id="pw-current" type="password" autocomplete="current-password" data-autofocus value={current} onInput={(e) => setCurrent(e.currentTarget.value)} />
        </div>
        <div class="f">
          <label for="pw-new">Contraseña nueva</label>
          <input class="in" id="pw-new" type="password" autocomplete="new-password" aria-describedby="pw-strength" value={next} onInput={(e) => setNext(e.currentTarget.value)} />
          <Strength id="pw-strength" level={next ? strength.level : -1} label={next ? strength.label : `Al menos ${MIN_PASSWORD} caracteres.`} />
        </div>
        <div class="f">
          <label for="pw-repeat">Repite la contraseña nueva</label>
          <input
            class="in"
            id="pw-repeat"
            type="password"
            autocomplete="new-password"
            aria-invalid={mismatch ? "true" : undefined}
            aria-describedby={mismatch ? "pw-repeat-hint" : undefined}
            value={repeat}
            onInput={(e) => setRepeat(e.currentTarget.value)}
          />
          {mismatch && (
            <span class="hint hint--error" id="pw-repeat-hint">
              No coincide con la contraseña nueva.
            </span>
          )}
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
            {busy ? "Guardando…" : "Cambiar contraseña"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function Strength({ id, level, label }: { id: string; level: number; label: string }) {
  return (
    <span class="strength" id={id} data-level={level} aria-live="polite">
      <span class="strength__bar" aria-hidden="true">
        <i />
        <i />
        <i />
      </span>
      <span class="hint">{label}</span>
    </span>
  );
}
