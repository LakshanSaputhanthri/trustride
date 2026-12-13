import { NextResponse, type NextRequest } from "next/server";

import { DEFAULT_LOCALE, isLocale } from "@/lib/i18n/config";

/**
 * One Next.js app, routed by host name:
 *   abc.<root>/si/...   → /site/abc/si/...   (company website)
 *   admin.<root>/...    → /admin/en/...      (company admin portal)
 *   driver.<root>/...   → /driver/en/...     (driver portal)
 *   <root>/...          → /...               (TrustRide platform landing)
 * The first path segment may be a locale (en | si); otherwise the default is used.
 */
const ROOT_DOMAIN = (process.env.NEXT_PUBLIC_ROOT_DOMAIN ?? "localhost:3000").toLowerCase();
const AREAS = new Set(["admin", "driver"]);
const RESERVED = new Set(["www", "api", "super", "app", "static", "media", "mail", "site"]);

export function proxy(request: NextRequest) {
  const host = (request.headers.get("host") ?? "").toLowerCase();
  const url = request.nextUrl.clone();

  // Never serve the internal route trees directly; they are only reachable via rewrites.
  if (/^\/(site|admin|driver)(\/|$)/.test(url.pathname)) {
    return new NextResponse(null, { status: 404 });
  }

  if (!host.endsWith(`.${ROOT_DOMAIN}`)) {
    return NextResponse.next();
  }
  const sub = host.slice(0, -(ROOT_DOMAIN.length + 1));
  if (!sub || sub.includes(".") || RESERVED.has(sub)) {
    return NextResponse.next();
  }

  const [, first = "", ...rest] = url.pathname.split("/");
  const locale = isLocale(first) ? first : DEFAULT_LOCALE;
  const tail = isLocale(first) ? rest.join("/") : [first, ...rest].filter(Boolean).join("/");

  const base = AREAS.has(sub) ? `/${sub}` : `/site/${sub}`;
  url.pathname = `${base}/${locale}${tail ? `/${tail}` : ""}`;
  return NextResponse.rewrite(url);
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|webp|ico)$).*)"],
};
