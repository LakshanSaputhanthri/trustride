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
