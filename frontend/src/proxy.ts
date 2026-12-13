import { NextResponse, type NextRequest } from "next/server";

import { DEFAULT_LOCALE, isLocale } from "@/lib/i18n/config";
import { hostInfo } from "@/lib/server/host";

/**
 * One Next.js app, routed by host name:
 *   abc.<root>/si/...   → /site/abc/si/...   (company website)
 *   admin.<root>/...    → /admin/en/...      (company admin portal)
 *   driver.<root>/...   → /driver/en/...     (driver portal)
 *   <root>/...          → /...               (TrustRide platform landing)
 * The first path segment may be a locale (en | si); otherwise the default is used.
 */
const API = process.env.API_INTERNAL_URL ?? process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
const TENANT_TTL_MS = 60_000;
const tenantCache = new Map<string, { exists: boolean; until: number }>();

/** Is there an active company with this subdomain? Cached briefly; on API errors, let the
 * page render (it shows its own error) instead of claiming the site doesn't exist. */
async function tenantExists(tenant: string): Promise<boolean> {
  const hit = tenantCache.get(tenant);
  if (hit && hit.until > Date.now()) return hit.exists;
  try {
    const res = await fetch(`${API}/public/company/`, { headers: { "X-Tenant": tenant }, cache: "no-store" });
    if (res.status !== 200 && res.status !== 404) return true;
    const exists = res.status === 200;
    if (tenantCache.size > 5000) tenantCache.clear();
    tenantCache.set(tenant, { exists, until: Date.now() + TENANT_TTL_MS });
    return exists;
  } catch {
    return true;
  }
}

const NOT_FOUND_HTML = `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Site not found</title></head>
<body style="font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0;color:#18181b">
<div style="text-align:center"><h1 style="font-size:1.5rem">This website doesn't exist</h1><p style="color:#71717a">Check the address and try again.</p></div></body></html>`;

export async function proxy(request: NextRequest) {
  const url = request.nextUrl.clone();

  // Never serve the internal route trees directly; they are only reachable via rewrites.
  if (/^\/(site|admin|driver)(\/|$)/.test(url.pathname)) {
    return new NextResponse(null, { status: 404 });
  }

  const info = hostInfo(request.headers.get("host"));
  if (info.kind === "platform") return NextResponse.next();
  if (info.kind === "site" && !(await tenantExists(info.tenant))) {
    return new NextResponse(NOT_FOUND_HTML, { status: 404, headers: { "content-type": "text/html; charset=utf-8" } });
  }

  const [, first = "", ...rest] = url.pathname.split("/");
  const locale = isLocale(first) ? first : DEFAULT_LOCALE;
  const tail = isLocale(first) ? rest.join("/") : [first, ...rest].filter(Boolean).join("/");

  const base = info.kind === "site" ? `/site/${info.tenant}` : `/${info.kind}`;
  url.pathname = `${base}/${locale}${tail ? `/${tail}` : ""}`;
  return NextResponse.rewrite(url);
}

export const config = {
  // /bff is the cookie-auth API bridge and must not be rewritten into an area.
  matcher: ["/((?!bff/|_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|webp|ico)$).*)"],
};
