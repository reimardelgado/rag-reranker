/** UI microcopy per site tone: "tu" (cercano, default) or "usted" (formal). */
export type Tone = "tu" | "usted";

export interface Microcopy {
  placeholder: string;
  inputLabel: string;
  greetingFallback: string;
  send: string;
  retry: string;
  close: string;
  typing: string;
  status: string;
  you: string;
  suggestions: string;
  sources: string;
  sourcesToggle: (n: number) => string;
  internet: string;
  internetHint: string;
  errorTitle: string;
  retryHint: string;
  offline: string;
  unavailable: string;
  loadError: string;
  rateLimited: (seconds: number) => string;
  rateReady: string;
  footer: string;
  newChat: string;
}

export function normalizeTone(tone: unknown): Tone {
  return tone === "usted" ? "usted" : "tu";
}

export function microcopy(tone: unknown, name: string): Microcopy {
  const formal = normalizeTone(tone) === "usted";
  return {
    placeholder: formal ? "Escriba su pregunta…" : "Escribe tu pregunta…",
    inputLabel: formal ? "Escriba su pregunta" : "Escribe tu pregunta",
    greetingFallback: `Hola, soy ${name}. ¿Qué ${formal ? "desea" : "quieres"} saber sobre los íberos de Jaén?`,
    send: "Enviar",
    retry: "Reintentar",
    close: "Cerrar el asistente",
    typing: `${name} está escribiendo…`,
    status: "En línea · responde con documentos",
    you: formal ? "Su pregunta" : "Tu pregunta",
    suggestions: "Preguntas sugeridas",
    sources: "Fuentes",
    sourcesToggle: (n) => `Fuentes (${n})`,
    internet: "Internet",
    internetHint: "fuente de internet, no verificada",
    errorTitle: "No se pudo responder",
    retryHint: formal
      ? "Ha fallado la respuesta. Vuelva a intentarlo en unos segundos."
      : "Ha fallado la respuesta. Vuelve a intentarlo en unos segundos.",
    offline: formal
      ? "Sin conexión. Compruebe su conexión a internet y vuelva a intentarlo."
      : "Sin conexión. Comprueba tu conexión a internet y vuelve a intentarlo.",
    unavailable: "El asistente no está disponible en este sitio",
    loadError: formal
      ? "No se pudo cargar el asistente. Recargue la página para intentarlo de nuevo."
      : "No se pudo cargar el asistente. Recarga la página para intentarlo de nuevo.",
    rateLimited: (s) =>
      formal
        ? `Ha enviado muchas preguntas seguidas. Podrá preguntar de nuevo en ${s} s.`
        : `Has enviado muchas preguntas seguidas. Podrás preguntar de nuevo en ${s} s.`,
    rateReady: formal ? "Ya puede volver a preguntar." : "Ya puedes volver a preguntar.",
    footer:
      "Respuestas basadas en el fondo documental del grupo de investigación de arqueología de la Universidad de Jaén",
    newChat: "Nueva conversación",
  };
}
