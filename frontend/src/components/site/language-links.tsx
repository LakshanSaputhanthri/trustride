"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

import { LOCALE_LABELS, LOCALES, isLocale } from "@/lib/i18n/config";

/** Same page in each language (keeps the current path, unlike the plain switcher). */
export function LanguageLinks({ current, className = "" }: { current: string; className?: string }) {
  const pathname = usePathname().replace(/^\/site\/[^/]+/, "");
  const [, first = "", ...rest] = pathname.split("/");
  const tail = isLocale(first) ? rest.join("/") : [first, ...rest].filter(Boolean).join("/");
  return (
    <nav className={`flex gap-2 text-sm ${className}`} aria-label="Language">
      {LOCALES.map((l) => (
        <Link
          key={l}
          href={`/${l}${tail ? `/${tail}` : ""}`}
          lang={l}
          aria-current={l === current ? "true" : undefined}
          className={l === current ? "font-semibold underline" : "opacity-75 hover:underline"}
        >
          {LOCALE_LABELS[l]}
        </Link>
      ))}
    </nav>
  );
}
