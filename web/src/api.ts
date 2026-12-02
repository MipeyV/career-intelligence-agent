import type {
  BrowserQuery,
  Capabilities,
  OpportunitiesView,
  SessionReady,
} from "./contracts";

let contextId = "";

export class ReadError extends Error {
  constructor(public readonly status: number) {
    super("Lecture indisponible");
  }
}

export async function connectSession() {
  const fragment = new URLSearchParams(location.hash.slice(1));
  const token = fragment.get("session");
  if (!token) {
    const response = await fetch("/api/v1/session", {
      credentials: "same-origin",
      cache: "no-store",
      redirect: "error",
    });
    if (!response.ok) throw new ReadError(response.status);
    contextId = ((await response.json()) as SessionReady).context_id;
    return;
  }
  // The launch capability never enters a request URL, storage, analytics or a bundle.
  history.replaceState(null, "", location.pathname + location.search);
  if (!/^[A-Za-z0-9_-]{32,128}$/.test(token)) throw new ReadError(401);
  const response = await fetch("/api/v1/session", {
    method: "POST",
    headers: { "X-Career-Bootstrap": token },
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) throw new ReadError(response.status);
  contextId = ((await response.json()) as SessionReady).context_id;
}

export async function read<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(path, {
    headers: { "X-Career-Context": contextId },
    signal,
    credentials: "same-origin",
    cache: "no-store",
    redirect: "error",
  });
  if (!response.ok) throw new ReadError(response.status);
  return response.json() as Promise<T>;
}

export const readCapabilities = (signal?: AbortSignal) =>
  read<Capabilities>("/api/v1/capabilities", signal);

export type BrowseQuery = Required<
  Pick<BrowserQuery, "search" | "company" | "decision" | "page">
> & {
  availability: NonNullable<BrowserQuery["availability"]> | "";
  selected_id?: NonNullable<BrowserQuery["selected_id"]>;
};

export const defaultQuery: BrowseQuery = {
  search: "",
  company: "",
  decision: "profile",
  availability: "",
  page: 1,
};

export function readOpportunities(query: BrowseQuery, signal?: AbortSignal) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value !== "" && value !== undefined) params.set(key, String(value));
  }
  return read<OpportunitiesView>(`/api/v1/opportunities?${params}`, signal);
}
