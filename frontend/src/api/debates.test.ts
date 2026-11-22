import { describe, it, expect, vi } from "vitest";
import { readEvents, fetchAnalyses, historyCursor } from "./debates";
import { request } from "./http";
import type { Message } from "./debate-contracts";

vi.mock("./http", async (original) => ({
  ...(await original<typeof import("./http")>()),
  request: vi.fn(),
}));

describe("chat reads", () => {
  it("batches analyses within the API bound and removes duplicate IDs", async () => {
    vi.mocked(request).mockReset().mockResolvedValue([]);
    const ids = Array.from({ length: 205 }, (_, i) => `m${i}`);
    await fetchAnalyses("chat", [...ids, "m0"]);
    expect(request).toHaveBeenCalledTimes(3);
    const requested = vi
      .mocked(request)
      .mock.calls.flatMap(([url]) =>
        new URL(String(url), "http://test").searchParams.getAll("message_ids"),
      );
    expect(requested).toEqual(ids);
  });

  it("refreshes from the earliest unfinished message to recover status updates", () => {
    const messages = [
      { sequence_no: 1, generation_status: "completed" },
      { sequence_no: 2, generation_status: "generating" },
      { sequence_no: 3, generation_status: "completed" },
    ] as Message[];
    expect(historyCursor(messages)).toBe(1);
    messages[1]!.generation_status = "failed";
    expect(historyCursor(messages)).toBe(3);
    expect(historyCursor([])).toBe(0);
  });
});
describe("SSE transport", () => {
  it("decodes fragmented UTF-8 and CRLF frames", async () => {
    const bytes = new TextEncoder().encode(
      'event: delta\r\ndata: {"content":"Привет"}\r\n\r\nevent: message_completed\ndata: {"id":"m"}\n\n',
    );
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        for (const b of bytes) c.enqueue(new Uint8Array([b]));
        c.close();
      },
    });
    const events: unknown[] = [];
    await readEvents(stream, (event, data) => events.push([event, data]));
    expect(events).toEqual([
      ["delta", { content: "Привет" }],
      ["message_completed", { id: "m" }],
    ]);
  });
  it("rejects an incomplete frame so history can be restored", async () => {
    const stream = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(new TextEncoder().encode("event: delta\ndata: {"));
        c.close();
      },
    });
    await expect(readEvents(stream, () => {})).rejects.toThrow("оборвался");
  });
});
