import { afterEach, expect, it, vi } from "vitest";
import { command, read } from "./api";

afterEach(() => vi.unstubAllGlobals());

it("keeps the fixed missing-catalog reason without using raw server error text", async () => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(
        new Response(
          JSON.stringify({ code: "catalog_missing", detail: "PRIVATE_PATH" }),
          { status: 503 },
        ),
      ),
  );
  await expect(read("/api/v1/opportunities")).rejects.toMatchObject({
    status: 503,
    code: "catalog_missing",
    message: "Lecture indisponible",
  });
});

it("reduces unknown error codes and malformed payloads to a safe unavailable reason", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ code: "PRIVATE_PATH" }), { status: 503 }),
    )
    .mockResolvedValueOnce(new Response("PRIVATE_HTML", { status: 503 }));
  vi.stubGlobal("fetch", fetch);
  for (let index = 0; index < 2; index++) {
    await expect(read("/api/v1/opportunities")).rejects.toMatchObject({
      status: 503,
      code: "unavailable",
      message: "Lecture indisponible",
    });
  }
});

it("never retries a command after an unknown network outcome", async () => {
  const fetch = vi.fn().mockRejectedValue(new TypeError("network unavailable"));
  vi.stubGlobal("fetch", fetch);
  await expect(
    command("/api/v1/search/drafts", { message: "Engineer" }),
  ).rejects.toThrow();
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledWith(
    "/api/v1/search/drafts",
    expect.objectContaining({
      method: "POST",
      cache: "no-store",
      redirect: "error",
      credentials: "same-origin",
    }),
  );
});
