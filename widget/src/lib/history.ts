import { splitAnswer } from "./sources";

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
}

/** The backend accepts at most 20 messages per request (widget_api.MAX_MESSAGES). */
export const MAX_SENT_MESSAGES = 20;
/** Upper bound kept in sessionStorage so a long chat cannot fill it. */
export const MAX_STORED_MESSAGES = 60;
const STORAGE_PREFIX = "asistente-ibero:conversation:";

/** The history to POST: assistant turns without their sources block, oldest trimmed. */
export function messagesForRequest(history: ChatMessage[]): ChatMessage[] {
  const clean: ChatMessage[] = [];
  for (const message of history) {
    const content = message.role === "assistant" ? splitAnswer(message.content).body.trim() : message.content;
    if (content.trim() === "") continue;
    clean.push({ role: message.role, content });
  }
  return clean.slice(-MAX_SENT_MESSAGES);
}

export function loadConversation(storage: Storage | null, key: string): ChatMessage[] {
  if (!storage) return [];
  try {
    const raw = storage.getItem(STORAGE_PREFIX + key);
    if (!raw) return [];
    const value: unknown = JSON.parse(raw);
    if (!Array.isArray(value)) return [];
    const valid = value.every(
      (m) =>
        m && typeof m === "object" && (m.role === "user" || m.role === "assistant") && typeof m.content === "string",
    );
    return valid ? (value as ChatMessage[]) : [];
  } catch {
    return [];
  }
}

export function saveConversation(storage: Storage | null, key: string, messages: ChatMessage[]): void {
  if (!storage) return;
  try {
    storage.setItem(STORAGE_PREFIX + key, JSON.stringify(messages.slice(-MAX_STORED_MESSAGES)));
  } catch {
    // Storage full or disabled (private mode): the chat still works in memory.
  }
}

export function clearConversation(storage: Storage | null, key: string): void {
  try {
    storage?.removeItem(STORAGE_PREFIX + key);
  } catch {
    /* ignore */
  }
}
