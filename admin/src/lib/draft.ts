/**
 * Draft state for a settings form: the saved values (base) and the edited
 * copy (draft) are plain JSON objects keyed by setting name. The draft is
 * dirty when any key differs; a save sends only the changed keys, each with
 * its whole new value (the backend replaces values, it does not merge).
 */
export type Values = Record<string, unknown>;

export function deepEqual(a: unknown, b: unknown): boolean {
  if (a === b) return true;
  if (typeof a !== typeof b || a === null || b === null || typeof a !== "object") return false;
  if (Array.isArray(a) !== Array.isArray(b)) return false;
  if (Array.isArray(a)) {
    const bb = b as unknown[];
    return a.length === bb.length && a.every((v, i) => deepEqual(v, bb[i]));
  }
  const ao = a as Record<string, unknown>;
  const bo = b as Record<string, unknown>;
  const ak = Object.keys(ao);
  const bk = Object.keys(bo);
  return ak.length === bk.length && ak.every((k) => k in bo && deepEqual(ao[k], bo[k]));
}

export function changedKeys(base: Values, draft: Values): string[] {
  const keys = new Set([...Object.keys(base), ...Object.keys(draft)]);
  return [...keys].filter((k) => !deepEqual(base[k], draft[k]));
}

export function diff(base: Values, draft: Values): Values {
  const out: Values = {};
  for (const key of changedKeys(base, draft)) out[key] = draft[key];
  return out;
}

export function isDirty(base: Values, draft: Values): boolean {
  return changedKeys(base, draft).length > 0;
}
