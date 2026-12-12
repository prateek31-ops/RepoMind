import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchStatus, isReady } from "./api";

const healthy = {
  database: true,
  vector: true,
  schema_current: true,
  redis: true,
  last_probe: null,
};
const signal = new AbortController().signal;
afterEach(() => vi.unstubAllGlobals());

describe("system status", () => {
  it("calls the versioned same-origin endpoint", async () => {
    const request = vi.fn().mockResolvedValue(Response.json(healthy));
    vi.stubGlobal("fetch", request);
    const status = await fetchStatus(signal);
    expect(request).toHaveBeenCalledWith(
      "/api/v1/status",
      expect.objectContaining({ cache: "no-store" }),
    );
    expect(isReady(status)).toBe(true);
  });
  it.each(["database", "vector", "schema_current", "redis"])(
    "requires %s",
    (key) => {
      expect(isReady({ ...healthy, [key]: false })).toBe(false);
    },
  );
  it.each([
    {},
    { ...healthy, redis: "true" },
    { ...healthy, last_probe: { state: "bogus" } },
  ])("rejects invalid status data", async (data) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(Response.json(data)));
    await expect(fetchStatus(signal)).rejects.toThrow(
      "Unexpected API response",
    );
  });
  it("does not surface raw error content", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(new Response("private details", { status: 500 })),
    );
    await expect(fetchStatus(signal)).rejects.toThrow("API unavailable");
  });
});
