/** Only same-site paths, never an external URL. */
export function safeNext(raw: unknown, lang: string): string {
  return typeof raw === "string" && raw.startsWith("/") && !raw.startsWith("//") ? raw : `/${lang}/my/bookings`;
}
