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
export function proxy(request: NextRequest) {
  const url = request.nextUrl.clone();

  // Never serve the internal route trees directly; they are only reachable via rewrites.
  if (/^\/(site|admin|driver)(\/|$)/.test(url.pathname)) {
    return new NextResponse(null, { status: 404 });
  }

  const info = hostInfo(request.headers.get("host"));
  if (info.kind === "platform") return NextResponse.next();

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
