import { useEffect, useState } from "preact/hooks";

export type LoadState<T> = { status: "loading" } | { status: "ready"; data: T } | { status: "error"; error: Error };

/** Runs a loader when deps change; reload() runs it again. */
export function useLoad<T>(load: () => Promise<T>, deps: unknown[]) {
  const [state, setState] = useState<LoadState<T>>({ status: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let alive = true;
    setState({ status: "loading" });
    load().then(
      (data) => alive && setState({ status: "ready", data }),
      (error: Error) => alive && setState({ status: "error", error }),
    );
    return () => {
      alive = false;
    };
  }, [...deps, tick]);
  return {
    state,
    reload: () => setTick((n) => n + 1),
    set: (data: T) => setState({ status: "ready", data }),
  };
}
