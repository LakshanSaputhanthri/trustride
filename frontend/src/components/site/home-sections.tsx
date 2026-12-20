import type { PublicReviews, PublicSite, PublicVehicle } from "@/lib/api";
import { type Dictionary, fill } from "@/lib/i18n";
import { pick, whatsappLink } from "@/lib/site-theme";

import { SiteIcon } from "./icons";
import { VehicleCard } from "./vehicle-card";

type Props = { site: PublicSite; lang: string; t: Dictionary };

function Cta({ lang, t, inverted = false }: { lang: string; t: Dictionary; inverted?: boolean }) {
  return (
    <a
      href={`/${lang}#vehicles`}
      className={`inline-flex rounded-lg px-6 py-3 font-semibold transition hover:opacity-90 ${inverted ? "bg-white text-zinc-900" : "brand-bg"}`}
    >
      {t.site.seeVehicles}
    </a>
  );
}

export function Hero({ site, lang, t }: Props) {
  const title = pick(site, "hero_title", lang) || t.site.hero;
  const subtitle = pick(site, "hero_subtitle", lang) || t.site.heroSub;

  if (site.template === "split") {
    return (
      <section className="brand-soft">
        <div className="mx-auto grid max-w-6xl items-center gap-10 px-6 py-16 md:grid-cols-2">
          <div className="flex flex-col items-start gap-5">
            <h1 className="brand-text text-4xl font-bold leading-tight md:text-5xl">{title}</h1>
            <p className="text-lg text-zinc-700">{subtitle}</p>
            <Cta lang={lang} t={t} />
          </div>
          {site.hero_image_url ? (
            // eslint-disable-next-line @next/next/no-img-element -- image comes from the API host
            <img src={site.hero_image_url} alt="" className="aspect-[4/3] w-full rounded-2xl object-cover shadow-xl" />
          ) : (
            <div className="brand-bg flex aspect-[4/3] w-full items-center justify-center rounded-2xl">
              <SiteIcon name="car" className="h-24 w-24 opacity-60" />
            </div>
          )}
        </div>
      </section>
    );
  }

  if (site.template === "minimal") {
    return (
      <section className="mx-auto max-w-6xl px-6 pb-8 pt-20">
        <div className="brand-border max-w-3xl border-l-4 pl-6">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight md:text-6xl">{title}</h1>
          <p className="mt-5 text-lg text-zinc-600">{subtitle}</p>
          <div className="mt-8">
            <Cta lang={lang} t={t} />
          </div>
        </div>
      </section>
    );
  }

  // classic: full-width photo (or brand colour) with the headline on top
  return (
    <section className="brand-bg relative isolate overflow-hidden">
      {site.hero_image_url && (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element -- image comes from the API host */}
          <img src={site.hero_image_url} alt="" className="absolute inset-0 -z-10 h-full w-full object-cover" />
          <div className="absolute inset-0 -z-10 bg-black/50" />
        </>
      )}
      <div className={`mx-auto flex max-w-4xl flex-col items-center gap-5 px-6 py-24 text-center md:py-32 ${site.hero_image_url ? "text-white" : ""}`}>
        <h1 className="text-4xl font-bold leading-tight md:text-5xl">{title}</h1>
        <p className="max-w-2xl text-lg opacity-90">{subtitle}</p>
        <Cta lang={lang} t={t} inverted />
      </div>
    </section>
  );
}

export function VehiclesSection({
  vehicles,
  lang,
  t,
  search = { start: "", end: "", driver: "" },
  dated = false,
}: {
  vehicles: PublicVehicle[];
  lang: string;
  t: Dictionary;
  search?: { start: string; end: string; driver: string };
  dated?: boolean;
}) {
  const s = t.site;
  // Carry the chosen dates to the vehicle page so its booking form starts filled in.
  const carry = new URLSearchParams();
  if (dated) {
    carry.set("start", search.start);
    carry.set("end", search.end);
  }
  if (search.driver === "1") carry.set("driver", "1");
  const query = carry.toString();
  const filtered = dated || search.driver;
  return (
    <section id="vehicles" className="mx-auto w-full max-w-6xl scroll-mt-6 px-6 py-14">
      <h2 className="mb-4 text-2xl font-semibold">{s.ourVehicles}</h2>
      <form method="get" action={`/${lang}#vehicles`} className="mb-6 grid gap-3 rounded-xl border border-zinc-200 bg-white p-4 sm:grid-cols-[1fr_1fr_auto_auto] sm:items-end">
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{t.booking.pickup}</span>
          <input type="datetime-local" name="start" defaultValue={search.start} required className="rounded-lg border border-zinc-300 px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{t.booking.return}</span>
          <input type="datetime-local" name="end" defaultValue={search.end} required className="rounded-lg border border-zinc-300 px-3 py-2" />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{s.driverFilter}</span>
          <select name="driver" defaultValue={search.driver} className="rounded-lg border border-zinc-300 px-3 py-2">
            <option value="">{s.anyDriver}</option>
            <option value="0">{s.withoutDriver}</option>
            <option value="1">{s.withDriver}</option>
          </select>
        </label>
        <button type="submit" className="brand-bg rounded-lg px-4 py-2 text-sm font-medium hover:opacity-90">
          {s.checkAvailability}
        </button>
      </form>
      {filtered && (
        <p className="mb-4 flex flex-wrap items-center gap-3 text-sm text-zinc-600">
          {dated ? fill(s.availableFor, { n: vehicles.length }) : fill(s.matching, { n: vehicles.length })}
          <a href={`/${lang}#vehicles`} className="underline">
            {s.clearSearch}
          </a>
        </p>
      )}
      {vehicles.length === 0 ? (
        <p className="text-zinc-500">{dated ? s.noneAvailable : s.noVehicles}</p>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {vehicles.map((v) => (
            <VehicleCard key={v.id} v={v} lang={lang} t={t} query={query} />
          ))}
        </div>
      )}
    </section>
  );
}

export function HighlightsSection({ site, lang, t }: Props) {
  if (site.highlights.length === 0) return null;
  const card = site.template === "minimal" ? "border border-zinc-200" : "bg-white shadow-sm";
  return (
    <section className={site.template === "minimal" ? "" : "brand-soft"}>
      <div className="mx-auto max-w-6xl px-6 py-14">
        <h2 className="mb-6 text-2xl font-semibold">{t.site.whyUs}</h2>
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {site.highlights.map((h) => (
            <div key={h.id} className={`flex flex-col gap-2 rounded-xl p-5 ${card}`}>
              <span className="brand-text">
                <SiteIcon name={h.icon} className="h-7 w-7" />
              </span>
              <h3 className="font-semibold">{pick(h, "title", lang)}</h3>
              {pick(h, "text", lang) && <p className="text-sm text-zinc-600">{pick(h, "text", lang)}</p>}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Stars({ rating, className = "" }: { rating: number; className?: string }) {
  return (
    <span className={`brand-text tracking-tight ${className}`} aria-label={`${rating}/5`}>
      {"★".repeat(Math.round(rating))}
      <span className="text-zinc-300">{"★".repeat(5 - Math.round(rating))}</span>
    </span>
  );
}

export function ReviewsSection({ reviews, t }: { reviews: PublicReviews; t: Dictionary }) {
  if (reviews.count === 0) return null;
  return (
    <section className="mx-auto w-full max-w-6xl px-6 py-14">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-2">
        <h2 className="text-2xl font-semibold">{t.site.reviewsTitle}</h2>
        {reviews.average !== null && (
          <p className="flex items-center gap-2 text-sm text-zinc-600">
            <Stars rating={reviews.average} className="text-lg" />
            {fill(t.site.reviewsAverage, { avg: reviews.average.toFixed(1), n: reviews.count })}
          </p>
        )}
      </div>
      <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
        {reviews.results.map((r) => (
          <figure key={r.id} className="flex flex-col gap-2 rounded-xl border border-zinc-200 p-5">
            <Stars rating={r.rating} />
            {r.comment && <blockquote className="whitespace-pre-line text-zinc-700">“{r.comment}”</blockquote>}
            <figcaption className="mt-auto text-sm text-zinc-500">
              {r.name || t.site.customer} · {r.vehicle}
            </figcaption>
            {r.reply && (
              <p className="rounded-lg bg-zinc-50 p-3 text-sm text-zinc-600">
                <span className="font-medium">{t.site.replyFrom}</span> {r.reply}
              </p>
            )}
          </figure>
        ))}
      </div>
    </section>
  );
}

export function AboutSection({ site, lang, t }: Props) {
  const about = pick(site, "about", lang);
  if (!about) return null;
  return (
    <section id="about" className="mx-auto w-full max-w-6xl scroll-mt-6 px-6 py-14">
      <h2 className="mb-4 text-2xl font-semibold">{t.site.aboutTitle}</h2>
      <p className="max-w-3xl whitespace-pre-line leading-relaxed text-zinc-700">{about}</p>
    </section>
  );
}

export function FaqSection({ site, lang, t }: Props) {
  if (site.faqs.length === 0) return null;
  return (
    <section className="mx-auto w-full max-w-6xl px-6 py-14">
      <h2 className="mb-4 text-2xl font-semibold">{t.site.faqTitle}</h2>
      <div className="max-w-3xl divide-y divide-zinc-200 border-y border-zinc-200">
        {site.faqs.map((f) => (
          <details key={f.id} className="group py-4">
            <summary className="cursor-pointer list-none font-medium marker:hidden">
              <span className="brand-text mr-2 inline-block transition group-open:rotate-45">+</span>
              {pick(f, "question", lang)}
            </summary>
            <p className="mt-2 whitespace-pre-line pl-5 text-zinc-700">{pick(f, "answer", lang)}</p>
          </details>
        ))}
      </div>
    </section>
  );
}

export function ContactSection({ site, lang, t }: Props) {
  const c = site.company;
  const hours = pick(site, "opening_hours", lang);
  const items: [string, React.ReactNode][] = [];
  if (c.phone) items.push([t.site.phone, <a key="p" href={`tel:${c.phone}`} className="hover:underline">{c.phone}</a>]);
  if (site.whatsapp)
    items.push([
      t.site.whatsapp,
      <a key="w" href={whatsappLink(site.whatsapp)} target="_blank" rel="noopener noreferrer" className="hover:underline">
        {site.whatsapp}
      </a>,
    ]);
  if (c.email) items.push([t.site.email, <a key="e" href={`mailto:${c.email}`} className="hover:underline">{c.email}</a>]);
  if (c.address) items.push([t.site.address, <span key="a" className="whitespace-pre-line">{c.address}</span>]);
  if (hours) items.push([t.site.hours, hours]);
  if (items.length === 0) return null;

  return (
    <section id="contact" className="mx-auto w-full max-w-6xl scroll-mt-6 px-6 py-14">
      <h2 className="mb-6 text-2xl font-semibold">{t.site.contactTitle}</h2>
      <dl className="grid max-w-3xl gap-x-8 gap-y-4 sm:grid-cols-2">
        {items.map(([label, value]) => (
          <div key={label}>
            <dt className="text-sm text-zinc-500">{label}</dt>
            <dd className="font-medium">{value}</dd>
          </div>
        ))}
      </dl>
      {site.map_url && (
        <a href={site.map_url} target="_blank" rel="noopener noreferrer" className="brand-text mt-6 inline-block font-medium hover:underline">
          {t.site.openMap} →
        </a>
      )}
    </section>
  );
}
