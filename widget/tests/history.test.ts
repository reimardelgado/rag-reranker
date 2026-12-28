import { describe, expect, it } from "vitest";
import { MAX_SENT_MESSAGES, loadConversation, messagesForRequest, saveConversation } from "../src/lib/history";
import type { ChatMessage } from "../src/lib/history";

function turns(n: number): ChatMessage[] {
  return Array.from({ length: n }, (_, i) => ({
    role: i % 2 === 0 ? "user" : "assistant",
    content: `m${i}`,
  })) as ChatMessage[];
}

describe("messagesForRequest", () => {
  it("sends at most 20 messages, dropping the oldest", () => {
    const history = turns(25); // ends with a user message (index 24)
    const sent = messagesForRequest(history);
    expect(MAX_SENT_MESSAGES).toBe(20);
    expect(sent).toHaveLength(20);
    expect(sent[0].content).toBe("m5");
    expect(sent[19]).toEqual({ role: "user", content: "m24" });
  });

  it("keeps short conversations whole", () => {
    expect(messagesForRequest(turns(3))).toEqual(turns(3));
  });

  it("removes the appended sources block from assistant turns and skips empty ones", () => {
    const history: ChatMessage[] = [
      { role: "user", content: "¿Dónde?" },
      { role: "assistant", content: "Aquí.\n\n---\n**Fuentes**\n- [a.pdf p.1]" },
      { role: "assistant", content: "" },
      { role: "user", content: "¿Y cuándo?" },
    ];
    expect(messagesForRequest(history)).toEqual([
      { role: "user", content: "¿Dónde?" },
      { role: "assistant", content: "Aquí." },
      { role: "user", content: "¿Y cuándo?" },
    ]);
  });
});

describe("conversation storage", () => {
  it("round-trips per site key and survives corrupt data", () => {
    sessionStorage.clear();
    saveConversation(sessionStorage, "pk_a", turns(2));
    expect(loadConversation(sessionStorage, "pk_a")).toEqual(turns(2));
    expect(loadConversation(sessionStorage, "pk_b")).toEqual([]);
    sessionStorage.setItem("asistente-ibero:conversation:pk_c", "{roto");
    expect(loadConversation(sessionStorage, "pk_c")).toEqual([]);
    sessionStorage.setItem("asistente-ibero:conversation:pk_d", JSON.stringify([{ role: "system", content: "x" }]));
    expect(loadConversation(sessionStorage, "pk_d")).toEqual([]);
  });
});
