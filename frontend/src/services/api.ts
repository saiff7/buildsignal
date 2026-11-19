/** Thin, typed client for the BuildSignal API. All data shown in the UI comes from these calls. */

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;
  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let demoUserId: number | null = null;
export function setDemoUser(id: number | null) {
  demoUserId = id;
}

function headers(extra?: HeadersInit): HeadersInit {
  const h: Record<string, string> = {};
  if (demoUserId) h["X-Demo-User"] = String(demoUserId);
  return { ...h, ...(extra as Record<string, string>) };
}

async function handle<T>(res: Response): Promise<T> {
  if (res.ok) {
    const type = res.headers.get("content-type") ?? "";
    return (type.includes("application/json") ? res.json() : res.text()) as Promise<T>;
  }
  let code = "http_error";
  let message = `Request failed (${res.status})`;
  let details: unknown;
  try {
    const body = await res.json();
    code = body.error ?? code;
    message = body.message ?? message;
    details = body.details;
  } catch {
    /* non-JSON error body: keep the generic message */
  }
  throw new ApiError(res.status, code, message, details);
}

export function qs(params: Record<string, unknown>): string {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  });
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const api = {
  get: <T>(path: string) => fetch(`/api${path}`, { headers: headers() }).then((r) => handle<T>(r)),
  post: <T>(path: string, body?: unknown) =>
    fetch(`/api${path}`, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      body: body === undefined ? undefined : JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  put: <T>(path: string, body: unknown) =>
    fetch(`/api${path}`, {
      method: "PUT",
      headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
    }).then((r) => handle<T>(r)),
  upload: <T>(path: string, form: FormData) =>
    fetch(`/api${path}`, { method: "POST", headers: headers(), body: form }).then((r) => handle<T>(r)),
  /** Fetch a text/CSV response and hand it to the browser as a download. */
  download: async (path: string, filename: string, body?: unknown) => {
    const res = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: headers(body === undefined ? undefined : { "Content-Type": "application/json" }),
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const text = await handle<string>(res);
    const url = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  },
};
