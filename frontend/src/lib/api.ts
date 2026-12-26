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

async function getAccessToken(): Promise<string | null> {
  const supabase = getSupabaseClient();
  if (supabase) {
    const { data } = await supabase.auth.getSession();
    if (data.session?.access_token) {
      return data.session.access_token;
    }
  }
  if (typeof window !== "undefined") {
    return window.localStorage.getItem("ytbat_dev_token");
  }
  return null;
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
