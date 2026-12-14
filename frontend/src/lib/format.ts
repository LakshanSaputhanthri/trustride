/** Money is stored as integer cents (LKR x 100). */
export function formatLKR(cents: number | null | undefined): string {
  if (cents === null || cents === undefined) return "-";
  return `Rs ${(cents / 100).toLocaleString("en-LK", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}`;
}

export function rupeesToCents(value: string): number | null {
  if (value.trim() === "") return null;
  const n = Number(value.replace(/,/g, ""));
  return Number.isFinite(n) ? Math.round(n * 100) : null;
}

export function centsToRupees(cents: number | null | undefined): string {
  return cents === null || cents === undefined ? "" : String(cents / 100);
}

export function formatKm(km: number | null | undefined): string {
  return km === null || km === undefined ? "-" : `${km.toLocaleString("en-LK")} km`;
}

export function formatDate(iso: string | null | undefined, locale = "en"): string {
  if (!iso) return "-";
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  return d.toLocaleDateString(locale === "si" ? "si-LK" : "en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

export const COMPANY_TZ = "Asia/Colombo";

/** Date + time shown in Sri Lanka time, whatever the browser's time zone. */
export function formatDateTime(iso: string | null | undefined, locale = "en"): string {
  if (!iso) return "-";
  return new Date(iso).toLocaleString(locale === "si" ? "si-LK" : "en-GB", {
    timeZone: COMPANY_TZ,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

/** A <input type="datetime-local"> value is Sri Lanka time; send it with the +05:30 offset. */
export function localInputToIso(value: string): string {
  return value ? `${value.length === 16 ? `${value}:00` : value}+05:30` : "";
}

/** ISO → value for <input type="datetime-local">, in Sri Lanka time. */
export function isoToLocalInput(iso: string): string {
  const d = new Date(new Date(iso).getTime() + 5.5 * 3600 * 1000);
  return d.toISOString().slice(0, 16);
}

export function formatMonth(year: number, month: number, locale = "en"): string {
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString(locale === "si" ? "si-LK" : "en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  });
}
