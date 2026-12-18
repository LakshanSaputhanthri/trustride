import Link from "next/link";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { PageContainer } from "@/components/site/page-container";

import { BookingWidget } from "@/components/site/booking-widget";
import { formatLKR } from "@/lib/format";
import { vehiclePrices } from "@/lib/vehicle-prices";
import { fill, getDictionary } from "@/lib/i18n";
import { getVehicle } from "@/lib/server/site";

export default function VehiclePage({ params }: PageProps<"/site/[tenant]/[lang]/vehicles/[id]">) {
  return (
    <PageContainer>
      <Suspense>
        <Vehicle params={params} />
      </Suspense>
    </PageContainer>
  );
}

async function Vehicle({ params }: { params: Promise<{ tenant: string; lang: string; id: string }> }) {
  const { tenant, lang, id } = await params;
  const v = await getVehicle(tenant, id);
  if (!v) notFound();
  const t = getDictionary(lang);
  const c = t.fleet.choices;
  const description = (lang === "si" && v.description_si) || v.description_en;

  return (
    <div className="flex w-full flex-col gap-6">
      <Link href={`/${lang}`} className="text-sm text-zinc-500 hover:underline">
        ← {t.site.back}
      </Link>
      <div className="grid gap-8 lg:grid-cols-[3fr_2fr]">
        <div className="flex flex-col gap-4">
          <div className="grid gap-2 sm:grid-cols-2">
            {v.photos.length === 0 && <div className="aspect-[4/3] rounded-xl bg-zinc-100 sm:col-span-2" />}
            {v.photos.map((src, i) => (
              // eslint-disable-next-line @next/next/no-img-element -- photos come from the API host
              <img key={src} src={src} alt="" className={`w-full rounded-xl object-cover ${i === 0 ? "aspect-[4/3] sm:col-span-2" : "aspect-[4/3]"}`} />
            ))}
          </div>
          <h1 className="text-2xl font-semibold">
            {v.make} {v.model} {v.year ?? ""}
          </h1>
          <ul className="flex flex-wrap gap-2 text-sm">
            {[
              c.category[v.category as keyof typeof c.category],
              c.transmission[v.transmission as keyof typeof c.transmission],
              c.fuel_type[v.fuel_type as keyof typeof c.fuel_type],
              fill(t.site.seats, { n: v.seats }),
              v.km_limit_per_day ? fill(t.site.kmPerDay, { km: v.km_limit_per_day }) : t.site.unlimitedKm,
            ].map((x) => (
              <li key={x} className="rounded-full bg-zinc-100 px-3 py-1">
                {x}
              </li>
            ))}
          </ul>
          <div className="flex flex-col gap-1">
            {vehiclePrices(v, t.site).map((p) => (
              <p key={p.label} className="text-2xl font-semibold">
                {formatLKR(p.cents)}{" "}
                <span className="text-base font-normal text-zinc-500">
                  {t.site.perDay} · {p.label}
                </span>
              </p>
            ))}
          </div>
          {description && <p className="whitespace-pre-line text-zinc-700">{description}</p>}
        </div>
        <div>
          <Suspense>
            <BookingWidget vehicle={v} lang={lang} t={t} />
          </Suspense>
        </div>
      </div>
    </div>
  );
}
