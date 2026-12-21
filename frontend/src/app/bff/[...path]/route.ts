/**
 * Backend-for-frontend: the browser talks to /bff/* on its own host; this handler
 * keeps the JWTs in httpOnly cookies and forwards to the Django API with them.
 * Page scripts never see a token.
 *
 * - Company sites (abc.<root>): the company comes from the host and can't be changed.
 * - Admin / driver portals: the browser picks the company with an X-Tenant header
 *   (or ?tenant= for file links); Django checks the user's membership.
 * - Login responses are stripped of tokens, which are set as cookies instead.
 */
import { NextResponse, type NextRequest } from "next/server";

import { hostInfo } from "@/lib/server/host";

const API = process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
const ACCESS = "tr_access";
const REFRESH = "tr_refresh";
const SECURE = process.env.NODE_ENV === "production";
const TOKEN_ROUTES = new Set(["auth/login/", "auth/site-login/", "auth/signup/"]);

function cookieOpts(maxAge: number) {
  return { httpOnly: true, secure: SECURE, sameSite: "lax" as const, path: "/", maxAge };
}

function setTokens(res: NextResponse, access: string, refresh?: string) {
  res.cookies.set(ACCESS, access, cookieOpts(60 * 30));
  if (refresh) res.cookies.set(REFRESH, refresh, cookieOpts(60 * 60 * 24 * 30));
}

function clearTokens(res: NextResponse) {
  res.cookies.set(ACCESS, "", cookieOpts(0));
  res.cookies.set(REFRESH, "", cookieOpts(0));
}

/** Reject cross-site writes: the Origin of a non-GET request must be this host. */
function sameOrigin(req: NextRequest): boolean {
  if (req.method === "GET" || req.method === "HEAD") return true;
  const origin = req.headers.get("origin");
  if (!origin) return false;
  try {
    return new URL(origin).host === req.headers.get("host");
  } catch {
    return false;
  }
}

async function forward(req: NextRequest, path: string, body: ArrayBuffer | undefined, token?: string) {
  const headers = new Headers();
  for (const name of ["accept", "accept-language", "content-type"]) {
    const v = req.headers.get(name);
    if (v) headers.set(name, v);
  }
  const info = hostInfo(req.headers.get("host"));
  const tenant =
    info.kind === "site" ? info.tenant : req.headers.get("x-tenant") || req.nextUrl.searchParams.get("tenant") || "";
  if (tenant) headers.set("x-tenant", tenant);
  if (token) headers.set("authorization", `Bearer ${token}`);
  // Pass the browser's address on, so Django's per-IP limits apply per visitor.
  const xff = req.headers.get("x-forwarded-for");
  const client = req.headers.get("x-real-ip") ?? xff?.split(",").at(-1)?.trim();
  if (client) headers.set("x-forwarded-for", client);

  const query = new URLSearchParams(req.nextUrl.searchParams);
  query.delete("tenant");
  const qs = query.toString();
  return fetch(`${API}/${path}${qs ? `?${qs}` : ""}`, {
    method: req.method,
    headers,
    body,
    cache: "no-store",
    redirect: "manual",
  });
}

async function refreshAccess(refresh: string): Promise<{ access: string; refresh?: string } | null> {
  const res = await fetch(`${API}/auth/refresh/`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ refresh }),
    cache: "no-store",
  });
  return res.ok ? res.json() : null;
}

async function handle(req: NextRequest, ctx: RouteContext<"/bff/[...path]">) {
  if (!sameOrigin(req)) return NextResponse.json({ detail: "Bad origin." }, { status: 403 });
  const segments = (await ctx.params).path;
  if (segments.some((s) => s === ".." || s === ".")) return NextResponse.json({ detail: "Not found." }, { status: 404 });
  const path = `${segments.join("/")}/`;

  if (path === "auth/logout/") {
    const res = NextResponse.json({ detail: "Logged out." });
    clearTokens(res);
    return res;
  }

  const body = req.method === "GET" || req.method === "HEAD" ? undefined : await req.arrayBuffer();
  let access = req.cookies.get(ACCESS)?.value;
  const refresh = req.cookies.get(REFRESH)?.value;
  let refreshed: { access: string; refresh?: string } | null = null;

  if (!access && refresh) {
    refreshed = await refreshAccess(refresh);
    access = refreshed?.access;
  }
  let upstream = await forward(req, path, body, access);
  if (upstream.status === 401 && refresh && !refreshed) {
    refreshed = await refreshAccess(refresh);
    if (refreshed) upstream = await forward(req, path, body, refreshed.access);
  }

  // Login: move the tokens into cookies
  if (TOKEN_ROUTES.has(path) && upstream.ok) {
    const data = await upstream.json();
    const { access: a, refresh: r, ...rest } = data;
    const res = NextResponse.json(rest, { status: upstream.status });
    setTokens(res, a, r);
    return res;
  }

  const headers = new Headers();
  for (const name of ["content-type", "content-disposition", "content-length"]) {
    const v = upstream.headers.get(name);
    if (v) headers.set(name, v);
  }
  headers.set("cache-control", "no-store");
  const res = new NextResponse(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers });
  if (refreshed) setTokens(res, refreshed.access, refreshed.refresh);
  else if (upstream.status === 401 && (access || refresh)) clearTokens(res);
  return res;
}

export const GET = handle;
export const POST = handle;
export const PATCH = handle;
export const PUT = handle;
export const DELETE = handle;
