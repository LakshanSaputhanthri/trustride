import Link from "next/link";

import type { PublicSite } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";
import { pick, whatsappLink } from "@/lib/site-theme";

import { UserMenu } from "./user-menu";
import { SiteIcon } from "./icons";
import { LanguageLinks } from "./language-links";

type Props = { site: PublicSite; lang: string; t: Dictionary };

function Brand({ site, lang }: { site: PublicSite; lang: string }) {
  return (
    <Link href={`/${lang}`} className="flex items-center gap-3 text-lg font-semibold">
      {site.logo_url && (
        // eslint-disable-next-line @next/next/no-img-element -- logo comes from the API host
        <img src={site.logo_url} alt="" className="h-9 w-auto max-w-32 object-contain" />
      )}
      <span>{site.company.name}</span>
    </Link>
  );
}

function NavLinks({ lang, t }: { lang: string; t: Dictionary }) {
  return (
    <nav className="hidden gap-5 text-sm font-medium md:flex">
      <a href={`/${lang}#vehicles`} className="hover:underline">
        {t.site.nav.vehicles}
      </a>
      <a href={`/${lang}#about`} className="hover:underline">
        {t.site.nav.about}
      </a>
      <a href={`/${lang}#contact`} className="hover:underline">
        {t.site.nav.contact}
      </a>
    </nav>
  );
}

export function SiteHeader({ site, lang, t }: Props) {
  // split: header in the brand colour; classic/minimal: white
  const tone = site.template === "split" ? "brand-bg" : "border-b border-zinc-200 bg-white";
  return (
    <header className={`${tone} print:hidden`}>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
        <Brand site={site} lang={lang} />
        <NavLinks lang={lang} t={t} />
        <div className="flex items-center gap-5">
          <UserMenu lang={lang} t={t} />
          <LanguageLinks current={lang} />
        </div>
      </div>
    </header>
  );
}

export function SiteFooter({ site, lang, t }: Props) {
  const c = site.company;
  const hours = pick(site, "opening_hours", lang);
  return (
    <footer className={`${site.template === "minimal" ? "border-t border-zinc-200" : "brand-bg"} print:hidden`}>
      <div className={`mx-auto grid max-w-6xl gap-6 px-6 pt-10 text-sm sm:grid-cols-3 ${site.whatsapp ? "pb-24" : "pb-10"}`}>
        <div className="flex flex-col gap-1">
          <p className="text-base font-semibold">{c.name}</p>
          {c.address && <p className="whitespace-pre-line opacity-80">{c.address}</p>}
        </div>
        <div className="flex flex-col gap-1 opacity-90">
          {c.phone && <a href={`tel:${c.phone}`}>{c.phone}</a>}
          {c.email && <a href={`mailto:${c.email}`}>{c.email}</a>}
          {hours && <p>{hours}</p>}
        </div>
        <div className="flex flex-col gap-1 opacity-90 sm:items-end">
          {(site.facebook_url || site.instagram_url) && <p className="font-medium">{t.site.followUs}</p>}
          {site.facebook_url && (
            <a href={site.facebook_url} rel="noopener noreferrer" target="_blank" className="hover:underline">
              Facebook
            </a>
          )}
          {site.instagram_url && (
            <a href={site.instagram_url} rel="noopener noreferrer" target="_blank" className="hover:underline">
              Instagram
            </a>
          )}
          <p className="mt-2 text-xs opacity-70">{t.site.poweredBy}</p>
        </div>
      </div>
    </footer>
  );
}

export function WhatsAppButton({ site, t }: { site: PublicSite; t: Dictionary }) {
  if (!site.whatsapp) return null;
  return (
    <a
      href={whatsappLink(site.whatsapp)}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={t.site.chatWhatsapp}
      className="fixed bottom-5 right-5 z-20 flex items-center gap-2 rounded-full bg-[#25d366] px-4 py-3 text-sm font-semibold text-white shadow-lg hover:brightness-95"
    >
      <SiteIcon name="phone" className="h-5 w-5" />
      <span className="hidden sm:inline">{t.site.chatWhatsapp}</span>
    </a>
  );
}
