import { DEFAULT_LOCALE, isLocale, type Locale } from "./config";
import en, { type Dictionary } from "./dictionaries/en";
import si from "./dictionaries/si";

const DICTIONARIES: Record<Locale, Dictionary> = { en, si };

export function getDictionary(locale: string): Dictionary {
  return DICTIONARIES[isLocale(locale) ? locale : DEFAULT_LOCALE];
}

/** Fill {placeholders}: t("Hi {name}", { name: "Nimal" }) */
export function fill(template: string, values: Record<string, string | number>): string {
  return template.replace(/\{(\w+)\}/g, (_, key) => String(values[key] ?? `{${key}}`));
}

export type { Dictionary, Locale };
