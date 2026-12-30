import { getSupabaseClient } from "./supabase";

const API_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  code?: string;

  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

let cachedToken: string | null = null;
let cachedExpiresAtMs = 0;
let authListenerBound = false;

function bindAuthListener(): void {
  if (authListenerBound || typeof window === "undefined") return;
  const supabase = getSupabaseClient();
  if (!supabase) return;
  authListenerBound = true;
  supabase.auth.onAuthStateChange((_event, session) => {
    cachedToken = session?.access_token ?? null;
    cachedExpiresAtMs = session?.expires_at ? session.expires_at * 1000 : 0;
  });
}

async function getAccessToken(): Promise<string | null> {
  bindAuthListener();
  const now = Date.now();
  if (cachedToken && (cachedExpiresAtMs === 0 || cachedExpiresAtMs - now > 60_000)) {
    return cachedToken;
  }

  const supabase = getSupabaseClient();
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    if (data.session?.access_token) {
      cachedToken = data.session.access_token;
      cachedExpiresAtMs = data.session.expires_at ? data.session.expires_at * 1000 : 0;
      return cachedToken;
    }
  }
  if (typeof window !== "undefined") {
    const devToken = window.localStorage.getItem("ytbat_dev_token");
    if (devToken) {
      cachedToken = devToken;
      cachedExpiresAtMs = 0;
      return devToken;
    }
  }
  return null;
}

export function clearCachedAuthToken(): void {
  cachedToken = null;
  cachedExpiresAtMs = 0;
}

export function notifyStudioRefresh(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent("ytbat:refresh"));
  }
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = await getAccessToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  if (!res.ok) {
    if (res.status === 401) {
      clearCachedAuthToken();
    }
    let message = `Request failed (${res.status})`;
    let code: string | undefined;
    try {
      const payload = await res.json();
      if (payload?.detail?.message) {
        message = payload.detail.message;
        code = payload.detail.code;
      } else if (typeof payload?.detail === "string") {
        message = payload.detail;
      } else if (payload?.message) {
        message = payload.message;
        code = payload.code;
      }
    } catch {
      // keep default error text
    }
    if (res.status === 401 && /bearer|token|auth/i.test(message)) {
      message = "Sign in to access your studio workspace.";
      code = code || "AUTH_REQUIRED";
    }
    throw new ApiError(message, res.status, code);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export function getMediaAssetUrl(assetId: string): string {
  return `${API_BASE}/api/v1/assets/${assetId}/download`;
}

export async function apiRequestBlob(path: string, init: RequestInit = {}): Promise<Blob> {
  const token = await getAccessToken();
  const headers = new Headers(init.headers || {});
  if (!headers.has("Content-Type") && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const p = await res.json();
      if (typeof p?.detail === "string") msg = p.detail;
    } catch {
      // ignore
    }
    throw new ApiError(msg, res.status);
  }
  return res.blob();
}
