export const MIN_PASSWORD = 12;

export interface Strength {
  level: 0 | 1 | 2 | 3;
  label: string;
}

/** A rough hint, not a policy: the backend enforces the 12-character minimum. */
export function passwordStrength(pw: string): Strength {
  if (pw.length < MIN_PASSWORD) return { level: 0, label: `Demasiado corta: mínimo ${MIN_PASSWORD} caracteres.` };
  let kinds = 0;
  if (/[a-záéíóúñü]/.test(pw)) kinds++;
  if (/[A-ZÁÉÍÓÚÑÜ]/.test(pw)) kinds++;
  if (/\d/.test(pw)) kinds++;
  if (/[^\p{L}\d]/u.test(pw)) kinds++;
  if (pw.length >= 20 || (pw.length >= 14 && kinds >= 3)) return { level: 3, label: "Fuerte." };
  if (kinds >= 2) return { level: 2, label: "Aceptable. Más largo es más seguro." };
  return { level: 1, label: "Débil: mezcla letras, números y signos, o alárgala." };
}
