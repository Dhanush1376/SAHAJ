import type { TokenPair, User } from "./types";

/** Thin fetch wrapper: JSON in/out, bearer auth, one transparent refresh on 401, typed errors. */
export class ApiError extends Error {
  constructor(public status: number, message: string, public detail?: unknown) { super(message); }
}

const KEY = "bg.auth";
type Stored = { access: string; refresh: string; user: User };
// sessionStorage (not localStorage): the session ends with the tab. See docs/SECURITY.md for the trade-off.
let auth: Stored | null = (() => { try { return JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch { return null; } })();
const listeners = new Set<(u: User | null) => void>();

export function currentUser(): User | null { return auth?.user ?? null; }
export function onAuthChange(fn: (u: User | null) => void) { listeners.add(fn); return () => { listeners.delete(fn); }; }
export function setAuth(p: TokenPair | null) {
  auth = p ? { access: p.access_token, refresh: p.refresh_token, user: p.user } : null;
  if (auth) sessionStorage.setItem(KEY, JSON.stringify(auth)); else sessionStorage.removeItem(KEY);
  listeners.forEach((l) => l(auth?.user ?? null));
}

function message(status: number, body: unknown): string {
  const d = (body as { detail?: unknown })?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  if (status === 429) return "Too many requests — please wait a minute.";
  return `Request failed (${status})`;
}

let refreshing: Promise<boolean> | null = null;
async function refresh(): Promise<boolean> {
  if (!auth) return false;
  refreshing ??= (async () => {
    try {
      const r = await fetch("/api/auth/refresh", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ refresh_token: auth!.refresh }) });
      if (!r.ok) { setAuth(null); return false; }
      setAuth(await r.json());
      return true;
    } finally { refreshing = null; }
  })();
  return refreshing;
}

export interface ReqOpts { method?: string; body?: unknown; form?: FormData | URLSearchParams; raw?: boolean; signal?: AbortSignal }

export async function api<T = unknown>(path: string, opts: ReqOpts = {}, retried = false): Promise<T> {
  const headers: Record<string, string> = {};
  if (auth) headers.Authorization = `Bearer ${auth.access}`;
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  const r = await fetch(path, { method: opts.method ?? (body ? "POST" : "GET"), headers, body, signal: opts.signal });
  if (r.status === 401 && auth && !retried && !path.startsWith("/api/auth/")) {
    if (await refresh()) return api<T>(path, opts, true);
  }
  if (!r.ok) {
    let b: unknown = null;
    try { b = await r.json(); } catch { /* non-JSON error */ }
    throw new ApiError(r.status, message(r.status, b), b);
  }
  if (opts.raw) return (await r.blob()) as T;
  return (await r.json()) as T;
}

export const qs = (o: Record<string, string | number | boolean | null | undefined>) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export async function login(username: string, password: string) {
  const form = new URLSearchParams({ username, password });
  const p = await api<TokenPair>("/api/auth/login", { form });
  setAuth(p);
  return p.user;
}
export async function register(username: string, password: string, display_name?: string) {
  const p = await api<TokenPair>("/api/auth/register", { body: { username, password, display_name: display_name || null } });
  setAuth(p);
  return p.user;
}
export async function logout() {
  const r = auth?.refresh;
  try { if (r) await api("/api/auth/logout", { body: { refresh_token: r } }); } catch { /* token may already be invalid */ }
  setAuth(null);
}

/** Multipart upload with progress (XHR, since fetch has no upload progress). Same auth + single refresh as api(). */
export function uploadWithProgress<T>(path: string, form: FormData, onProgress: (fraction: number) => void, retried = false): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    if (auth) xhr.setRequestHeader("Authorization", `Bearer ${auth.access}`);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    xhr.upload.onload = () => onProgress(1);
    xhr.onerror = () => reject(new ApiError(0, "Network error — please check your connection."));
    xhr.onload = async () => {
      let body: unknown = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* non-JSON */ }
      if (xhr.status === 401 && auth && !retried) {
        if (await refresh()) { uploadWithProgress<T>(path, form, onProgress, true).then(resolve, reject); return; }
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else reject(new ApiError(xhr.status, message(xhr.status, body), body));
    };
    xhr.send(form);
  });
}
