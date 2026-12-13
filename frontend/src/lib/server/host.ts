/** Work out which area and company a request host belongs to (shared with proxy.ts). */
const ROOT_DOMAIN = (process.env.NEXT_PUBLIC_ROOT_DOMAIN ?? "localhost:3000").toLowerCase();
const AREAS = new Set(["admin", "driver"]);
const RESERVED = new Set(["www", "api", "super", "app", "static", "media", "mail", "site"]);

export type HostInfo =
  | { kind: "site"; tenant: string }
  | { kind: "admin" | "driver" }
  | { kind: "platform" };

export function hostInfo(host: string | null): HostInfo {
  const h = (host ?? "").toLowerCase();
  if (!h.endsWith(`.${ROOT_DOMAIN}`)) return { kind: "platform" };
  const sub = h.slice(0, -(ROOT_DOMAIN.length + 1));
  if (!sub || sub.includes(".") || RESERVED.has(sub)) return { kind: "platform" };
  if (AREAS.has(sub)) return { kind: sub as "admin" | "driver" };
  return { kind: "site", tenant: sub };
}
