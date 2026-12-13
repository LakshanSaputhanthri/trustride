"use client";

import { ApiError } from "./api";

type Options = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  /** Company slug. Only used on the admin/driver portals; company sites use their host. */
  tenant?: string | null;
  locale?: string;
};

/** "/bookings/5/?x=1" → "/bff/bookings/5?x=1". Next.js redirects trailing slashes;
 * the bridge adds Django's slash back. */
function bffPath(path: string): string {
  return `/bff${path.replace(/\/+(?=\?|$)/, "")}`;
}

/** Call the Django API through this host's /bff bridge (auth is in httpOnly cookies). */
export async function bff<T = unknown>(path: string, opts: Options = {}): Promise<T> {
  const isForm = opts.body instanceof FormData;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (opts.tenant) headers["X-Tenant"] = opts.tenant;
  if (opts.locale) headers["Accept-Language"] = opts.locale;
  const res = await fetch(bffPath(path), {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: isForm ? (opts.body as FormData) : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    credentials: "same-origin",
    cache: "no-store",
  });
  const data = res.status === 204 ? {} : await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

/** Turn an absolute API URL (e.g. a private file link) into a same-host /bff link. */
export function bffLink(apiUrl: string, tenant?: string | null): string {
  const path = new URL(apiUrl, "http://x").pathname.replace(/^\/api/, "");
  return `${bffPath(path)}${tenant ? `?tenant=${encodeURIComponent(tenant)}` : ""}`;
}
