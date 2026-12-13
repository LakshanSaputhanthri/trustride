import Link from "next/link";

import { LOCALE_LABELS, LOCALES, type Locale } from "@/lib/i18n/config";

/** Links to the same page in each language. `path` is the page path after the locale. */
export function LanguageSwitcher({ current, path = "" }: { current: Locale; path?: string }) {
  return (
    <nav className="flex gap-2 text-sm" aria-label="Language">
      {LOCALES.map((l) => (
        <Link
          key={l}
          href={`/${l}${path}`}
          lang={l}
          aria-current={l === current ? "true" : undefined}
          className={l === current ? "font-semibold underline" : "text-zinc-600 hover:underline"}
        >
          {LOCALE_LABELS[l]}
        </Link>
      ))}
    </nav>
  );
}
