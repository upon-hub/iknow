import { describe, expect, it, vi } from "vitest";
import { apiFetch } from "@/lib/api";

describe("apiFetch", () => {
  it("parses JSON on success", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ hello: "world" }), { status: 200 }),
    );
    const result = await apiFetch<{ hello: string }>("/foo");
    expect(result).toEqual({ hello: "world" });
    expect(fetchSpy).toHaveBeenCalledOnce();
  });

  it("throws with status and body on non-2xx", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response("nope", { status: 503 }),
    );
    await expect(apiFetch("/bar")).rejects.toThrow(/API 503: nope/);
  });
});
