import { useEffect, useState } from "react";
import { ReadError } from "./api";
import type { SafeError } from "./contracts";

export type ReadState<T> =
  | { kind: "loading" }
  | { kind: "ready"; data: T }
  | { kind: "error"; status: number; code: SafeError["code"] };

export function useRead<T>(
  load: (signal: AbortSignal) => Promise<T>,
  scope?: string,
): ReadState<T> {
  const [result, setResult] = useState<{
    load: typeof load;
    scope?: string;
    value: ReadState<T>;
  }>({
    load,
    scope,
    value: { kind: "loading" },
  });
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    load(controller.signal).then(
      (data) => {
        if (active) setResult({ load, scope, value: { kind: "ready", data } });
      },
      (error: unknown) => {
        if (active) {
          setResult({
            load,
            scope,
            value: {
              kind: "error",
              status: error instanceof ReadError ? error.status : 503,
              code: error instanceof ReadError ? error.code : "unavailable",
            },
          });
        }
      },
    );
    return () => {
      active = false;
      controller.abort();
    };
  }, [load, scope]);
  // Do not display a prior scope's counts/detail while the new query is in flight.
  return result.load === load && result.scope === scope
    ? result.value
    : { kind: "loading" };
}
