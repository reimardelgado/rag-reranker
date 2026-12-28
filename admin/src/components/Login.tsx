import { useRef, useState } from "preact/hooks";
import { RateLimitedError } from "../lib/api";
import type { AdminApi, Me } from "../lib/api";
import { formatWait } from "../lib/format";
import { Icon } from "./ui";

const GENERIC = "Usuario o contraseña incorrectos.";
const MISSING = "Escribe tu usuario y tu contraseña.";

export function Login({ api, onLoggedIn, notice }: { api: AdminApi; onLoggedIn: (me: Me) => void; notice?: string }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const userRef = useRef<HTMLInputElement>(null);
  const passRef = useRef<HTMLInputElement>(null);

  const submit = async (event: Event) => {
    event.preventDefault();
    if (busy) return;
    // Entrar stays available: an incomplete form names what is missing and
    // moves the focus there instead of sending.
    // Read the fields themselves: a submit can arrive before the last input
    // event's state update has rendered.
    const user = (userRef.current?.value ?? username).trim();
    const pass = passRef.current?.value ?? password;
    if (!user || !pass) {
      setError(MISSING);
      (user ? passRef : userRef).current?.focus();
      return;
    }
    setBusy(true);
    setError("");
    try {
      onLoggedIn(await api.login(user, pass));
    } catch (e) {
      setPassword("");
      if (e instanceof RateLimitedError) {
        setError(`Demasiados intentos seguidos. Espera ${formatWait(e.retryAfter)} antes de volver a intentarlo.`);
      } else if ((e as { status?: number }).status === 401 || (e as { status?: number }).status === 422) {
        // Never echo the username or say which of the two was wrong.
        setError(GENERIC);
      } else {
        setError((e as Error).message);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <main class="login">
      <div class="login__card">
        <div class="band band--card" aria-hidden="true" />
        <h1>Asistente Íbero UJA</h1>
        <p class="login__sub">Panel de administración</p>
        {notice && (
          <p class="notice" role="status">
            {notice}
          </p>
        )}
        <form onSubmit={submit} noValidate>
          <div class="f">
            <label for="login-user">Usuario</label>
            <input
              class="in"
              id="login-user"
              ref={userRef}
              name="username"
              autocomplete="username"
              autoCapitalize="none"
              spellcheck={false}
              required
              value={username}
              onInput={(e) => setUsername(e.currentTarget.value)}
            />
          </div>
          <div class="f">
            <label for="login-pass">Contraseña</label>
            <input
              class="in"
              id="login-pass"
              ref={passRef}
              name="password"
              type="password"
              autocomplete="current-password"
              required
              value={password}
              aria-invalid={error ? "true" : undefined}
              aria-describedby={error ? "login-error" : undefined}
              onInput={(e) => setPassword(e.currentTarget.value)}
            />
          </div>
          {error && (
            <p class="form-error" id="login-error" role="alert">
              {error}
            </p>
          )}
          <button class="primary primary--block" type="submit" disabled={busy} aria-busy={busy}>
            {busy ? "Entrando…" : "Entrar"}
          </button>
        </form>
        <p class="hint login__foot">
          <Icon name="alert" size={14} /> Si olvidaste la contraseña, pide a otra persona administradora que te cree una cuenta nueva.
        </p>
      </div>
    </main>
  );
}
