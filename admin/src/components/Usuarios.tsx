import { useState } from "preact/hooks";
import type { AdminApi, AdminUser, Me } from "../lib/api";
import { formatDate } from "../lib/format";
import { MIN_PASSWORD, passwordStrength } from "../lib/password";
import { useLoad } from "../lib/useLoad";
import { Strength } from "./PasswordDialog";
import { Empty, ErrorState, Skeleton, useToast } from "./ui";

export function Usuarios({ api, me }: { api: AdminApi; me: Me }) {
  const toast = useToast();
  const users = useLoad(() => api.listUsers(), [api]);
  const [rowError, setRowError] = useState("");
  const [busy, setBusy] = useState("");

  const toggle = async (user: AdminUser) => {
    setBusy(user.username);
    setRowError("");
    try {
      await api.setUserDisabled(user.username, !user.disabled);
      toast(user.disabled ? `Cuenta de ${user.username} activada` : `Cuenta de ${user.username} desactivada`);
      users.reload();
    } catch (e) {
      setRowError((e as Error).message);
    } finally {
      setBusy("");
    }
  };

  return (
    <div class="work work--full">
      <div class="head">
        <h1 class="page-title">Usuarios</h1>
      </div>
      <div class="split">
        <section class="block" aria-labelledby="users-list">
          <h2 id="users-list" class="section-title">Personas administradoras</h2>
          {rowError && (
            <p class="form-error" role="alert">
              {rowError}
            </p>
          )}
          {users.state.status === "loading" && <Skeleton lines={4} label="Cargando usuarios…" />}
          {users.state.status === "error" && <ErrorState message={users.state.error.message} onRetry={users.reload} />}
          {users.state.status === "ready" &&
            (users.state.data.length === 0 ? (
              <Empty>No hay usuarios.</Empty>
            ) : (
              <div class="table-wrap">
                <table class="table">
                  <caption class="vh">Personas administradoras</caption>
                  <thead>
                    <tr>
                      <th scope="col">Usuario</th>
                      <th scope="col">Estado</th>
                      <th scope="col">Último acceso</th>
                      <th scope="col">
                        <span class="vh">Acciones</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {users.state.data.map((u) => (
                      <tr key={u.username}>
                        <td>
                          {u.username}
                          {u.username === me.username && <span class="hint"> (tú)</span>}
                        </td>
                        <td>
                          <span class={"pill " + (u.disabled ? "pill--off" : u.locked ? "pill--warn" : "pill--on")}>
                            {u.disabled ? "Desactivada" : u.locked ? "Bloqueada temporalmente" : "Activa"}
                          </span>
                        </td>
                        <td class="num nowrap">{formatDate(u.last_login_at)}</td>
                        <td class="actions">
                          <button class="ghost ghost--small" type="button" disabled={busy !== ""} aria-busy={busy === u.username} onClick={() => toggle(u)}>
                            {u.disabled ? "Activar" : "Desactivar"}
                            <span class="vh"> {u.username}</span>
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          <p class="hint">No puedes desactivar tu propia cuenta ni la última cuenta activa: el panel se quedaría sin acceso.</p>
        </section>
        <NewUser api={api} onCreated={users.reload} />
      </div>
    </div>
  );
}

function NewUser({ api, onCreated }: { api: AdminApi; onCreated: () => void }) {
  const toast = useToast();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const strength = passwordStrength(password);

  const submit = async (event: Event) => {
    event.preventDefault();
    if (!username.trim()) return setError("Escribe un nombre de usuario.");
    if (password.length < MIN_PASSWORD) return setError(`La contraseña debe tener al menos ${MIN_PASSWORD} caracteres.`);
    setBusy(true);
    setError("");
    try {
      const user = await api.createUser(username.trim(), password);
      toast(`Cuenta de ${user?.username ?? username.trim()} creada`);
      setUsername("");
      setPassword("");
      onCreated();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section class="block" aria-labelledby="users-new">
      <h2 id="users-new" class="section-title">Nueva cuenta</h2>
      <form onSubmit={submit} noValidate>
        <div class="f">
          <label for="user-new-name">Usuario</label>
          <input class="in" id="user-new-name" autocomplete="off" spellcheck={false} value={username} onInput={(e) => setUsername(e.currentTarget.value)} />
        </div>
        <div class="f">
          <label for="user-new-pass">Contraseña</label>
          <input class="in" id="user-new-pass" type="password" autocomplete="new-password" aria-describedby="user-new-strength" value={password} onInput={(e) => setPassword(e.currentTarget.value)} />
          <Strength id="user-new-strength" level={password ? strength.level : -1} label={password ? strength.label : `Al menos ${MIN_PASSWORD} caracteres. Compártela por un canal seguro.`} />
        </div>
        {error && (
          <p class="form-error" role="alert">
            {error}
          </p>
        )}
        <button class="primary" type="submit" disabled={busy} aria-busy={busy}>
          {busy ? "Creando…" : "Crear cuenta"}
        </button>
      </form>
    </section>
  );
}
