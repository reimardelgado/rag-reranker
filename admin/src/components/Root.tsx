import { useEffect, useState } from "preact/hooks";
import { UnauthorizedError } from "../lib/api";
import type { AdminApi, Me } from "../lib/api";
import { Login } from "./Login";
import { Shell } from "./Shell";
import { ErrorState, Skeleton, ToastProvider } from "./ui";

type Auth =
  | { status: "checking" }
  | { status: "anon"; notice?: string }
  | { status: "error"; message: string }
  | { status: "in"; me: Me };

export function Root({ api }: { api: AdminApi }) {
  const [auth, setAuth] = useState<Auth>({ status: "checking" });

  const check = () => {
    setAuth({ status: "checking" });
    api.me().then(
      (me) => setAuth({ status: "in", me }),
      (error) =>
        setAuth(
          error instanceof UnauthorizedError
            ? { status: "anon" }
            : { status: "error", message: (error as Error).message },
        ),
    );
  };

  useEffect(() => {
    api.onUnauthorized = () => {
      api.setCsrf(null);
      setAuth({ status: "anon", notice: "Tu sesión ha caducado. Vuelve a entrar." });
    };
    check();
    return () => {
      api.onUnauthorized = undefined;
    };
  }, [api]);

  return (
    <ToastProvider>
      {auth.status === "checking" && (
        <main class="login">
          <Skeleton lines={2} label="Comprobando la sesión…" />
        </main>
      )}
      {auth.status === "error" && (
        <main class="login">
          <ErrorState message={auth.message} onRetry={check} />
        </main>
      )}
      {auth.status === "anon" && <Login api={api} notice={auth.notice} onLoggedIn={(me) => setAuth({ status: "in", me })} />}
      {auth.status === "in" && (
        <Shell
          api={api}
          me={auth.me}
          onLogout={async () => {
            try {
              await api.logout();
            } catch {
              /* the cookie may already be gone */
            }
            setAuth({ status: "anon", notice: "Has salido del panel." });
          }}
        />
      )}
    </ToastProvider>
  );
}
