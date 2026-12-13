/** Thin client for the Django API. The tenant (company slug) travels in the X-Tenant header. */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public data: Record<string, unknown>,
  ) {
    super(typeof data?.detail === "string" ? data.detail : `API error ${status}`);
  }
}

type ApiOptions = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  tenant?: string;
  token?: string | null;
  locale?: string;
  cache?: RequestCache;
};

export async function api<T = unknown>(path: string, opts: ApiOptions = {}): Promise<T> {
  const isForm = typeof FormData !== "undefined" && opts.body instanceof FormData;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (opts.tenant) headers["X-Tenant"] = opts.tenant;
  if (opts.token) headers["Authorization"] = `Bearer ${opts.token}`;
  if (opts.locale) headers["Accept-Language"] = opts.locale;

  const res = await fetch(`${API_URL}${path}`, {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: isForm ? (opts.body as FormData) : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    cache: opts.cache ?? "no-store",
  });
  const data = res.status === 204 ? {} : await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export type PublicCompany = {
  name: string;
  slug: string;
  phone: string;
  email: string;
  address: string;
  default_language: string;
};

export type Membership = { company_slug: string; company_name: string; role: string };
export type Me = {
  id: number;
  phone: string;
  full_name: string;
  email: string;
  preferred_language: string;
  memberships: Membership[];
};
export type AuthResponse = { access: string; refresh: string; user: Me };

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };
