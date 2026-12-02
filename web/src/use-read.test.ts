import { act, renderHook, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { useRead } from "./use-read";
import { ReadError } from "./api";

it("clears old private presentation when a new route scope loses its session", async () => {
  let rejectNext!: (error: Error) => void;
  const load = vi.fn((_signal: AbortSignal) =>
    Promise.resolve("synthetic old preferences"),
  );
  const { result, rerender } = renderHook(({ scope }) => useRead(load, scope), {
    initialProps: { scope: "/" },
  });
  await waitFor(() => expect(result.current.kind).toBe("ready"));
  load.mockImplementationOnce(
    () =>
      new Promise((_resolve, reject) => {
        rejectNext = reject;
      }),
  );
  rerender({ scope: "/profile" });
  expect(result.current).toEqual({ kind: "loading" });
  await act(async () => rejectNext(new ReadError(401)));
  expect(result.current).toEqual({
    kind: "error",
    status: 401,
    code: "unavailable",
  });
});

it("ignores a late response from an old query even if the transport ignores cancellation", async () => {
  let first!: (value: string) => void;
  let second!: (value: string) => void;
  const old = vi.fn(
    (_signal: AbortSignal) =>
      new Promise<string>((resolve) => {
        first = resolve;
      }),
  );
  const current = vi.fn(
    (_signal: AbortSignal) =>
      new Promise<string>((resolve) => {
        second = resolve;
      }),
  );
  const { result, rerender } = renderHook(({ load }) => useRead(load), {
    initialProps: { load: old },
  });
  rerender({ load: current });
  expect(result.current).toEqual({ kind: "loading" });
  await act(async () => second("current snapshot"));
  await waitFor(() =>
    expect(result.current).toEqual({ kind: "ready", data: "current snapshot" }),
  );
  await act(async () => first("stale snapshot"));
  expect(result.current).toEqual({ kind: "ready", data: "current snapshot" });
  expect(old.mock.calls[0][0].aborted).toBe(true);
});
