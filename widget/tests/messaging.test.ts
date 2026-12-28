import { describe, expect, it } from "vitest";
import { makeMessage, readMessage } from "../src/lib/messaging";

const HOST = "https://chat.example.org";
const frameWindow = {};

function evt(origin: string, data: unknown, source: unknown = frameWindow) {
  return { origin, data, source };
}

describe("readMessage (postMessage origin guard)", () => {
  it("accepts a well-formed message from the expected origin and source", () => {
    const msg = makeMessage("unread", { count: 2 });
    expect(readMessage(evt(HOST, msg), { origin: HOST, source: frameWindow })).toEqual(msg);
  });

  it("rejects messages from any other origin, even with a valid shape", () => {
    const msg = makeMessage("close");
    expect(readMessage(evt("https://evil.example", msg), { origin: HOST, source: frameWindow })).toBeNull();
    expect(readMessage(evt("null", msg), { origin: HOST })).toBeNull();
    expect(readMessage(evt(HOST + ".evil.example", msg), { origin: HOST })).toBeNull();
  });

  it("rejects messages from another window on the right origin", () => {
    expect(readMessage(evt(HOST, makeMessage("close"), {}), { origin: HOST, source: frameWindow })).toBeNull();
  });

  it("rejects foreign namespaces, unknown types and bad payloads", () => {
    const opts = { origin: HOST, source: frameWindow };
    expect(readMessage(evt(HOST, { ns: "otro", v: 1, type: "close" }), opts)).toBeNull();
    expect(readMessage(evt(HOST, { ns: "asistente-ibero", v: 1, type: "eval" }), opts)).toBeNull();
    expect(readMessage(evt(HOST, "close"), opts)).toBeNull();
    expect(readMessage(evt(HOST, { ns: "asistente-ibero", v: 1, type: "unread", count: -1 }), opts)).toBeNull();
    expect(readMessage(evt(HOST, { ns: "asistente-ibero", v: 1, type: "resize", height: "9e9" }), opts)).toBeNull();
    expect(
      readMessage(evt(HOST, { ns: "asistente-ibero", v: 1, type: "ready", launcher: { action: "red; x:y" } }), opts),
    ).toBeNull();
  });

  it("never accepts a wildcard or empty expected origin", () => {
    expect(readMessage(evt("*", makeMessage("close")), { origin: "*" })).toBeNull();
    expect(readMessage(evt("", makeMessage("close")), { origin: "" })).toBeNull();
  });
});
