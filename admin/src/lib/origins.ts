/**
 * Client-side check of an allowed origin, mirroring docs/widget-api.md
 * (the backend validates again and its 422 text wins).
 */
export function originError(raw: string): string | null {
  const value = raw.trim();
  if (value === "") return "Escribe un origen.";
  if (!/^https?:\/\//i.test(value)) return "Debe empezar por https:// o http://.";
  if (value.includes("*")) return "No se admiten comodines (*).";
  let url: URL;
  try {
    url = new URL(value);
  } catch {
    return "No es un origen válido.";
  }
  const rest = value.replace(/^https?:\/\/[^/?#]*/i, "");
  if (rest !== "") return "Sin ruta ni barra final: solo esquema://dominio[:puerto].";
  if (url.username || url.password || value.includes("@")) return "No se admite usuario ni contraseña en el origen.";
  if (/[^\x00-\x7f]/.test(value)) return "Escribe el dominio sin tildes, en su forma xn--.";
  return null;
}

export function normalizeOrigin(raw: string): string {
  const url = new URL(raw.trim());
  return url.origin.toLowerCase();
}
