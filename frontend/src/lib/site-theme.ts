/** Helpers for company website theming and bilingual content. */

/** Readable text colour (near-black or white) on top of a #rrggbb background. */
export function foregroundFor(hex: string): string {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return "#ffffff";
  const n = parseInt(m[1], 16);
  const lin = (c: number) => {
    const v = c / 255;
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  };
  const L = 0.2126 * lin((n >> 16) & 255) + 0.7152 * lin((n >> 8) & 255) + 0.0722 * lin(n & 255);
  // Compare contrast against white vs near-black (#18181b, L≈0.011)
  return (1.05 / (L + 0.05) >= (L + 0.05) / 0.061) ? "#ffffff" : "#18181b";
}

/** CSS variables for a company's brand colour. */
export function brandStyle(hex: string): React.CSSProperties {
  return { "--brand": hex, "--brand-fg": foregroundFor(hex) } as React.CSSProperties;
}

/** obj[`${field}_${lang}`], falling back to English. */
export function pick<T extends object>(obj: T, field: string, lang: string): string {
  const rec = obj as Record<string, unknown>;
  const value = rec[`${field}_${lang}`];
  return (typeof value === "string" && value) || (rec[`${field}_en`] as string) || "";
}

/** wa.me link for an E.164 number. */
export function whatsappLink(e164: string): string {
  return `https://wa.me/${e164.replace(/\D/g, "")}`;
}
