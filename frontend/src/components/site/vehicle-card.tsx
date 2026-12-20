import Link from "next/link";

import type { PublicVehicle } from "@/lib/api";
import { formatLKR } from "@/lib/format";
import { fill, type Dictionary } from "@/lib/i18n";
import { vehiclePrices } from "@/lib/vehicle-prices";

export function VehicleCard({ v, lang, t, query = "" }: { v: PublicVehicle; lang: string; t: Dictionary; query?: string }) {
  const c = t.fleet.choices;
  return (
    <Link
      href={`/${lang}/vehicles/${v.id}${query ? `?${query}` : ""}`}
      className="group flex flex-col overflow-hidden rounded-xl border border-zinc-200 bg-white transition hover:shadow-md"
    >
      <div className="aspect-[4/3] bg-zinc-100">
        {v.photos[0] && (
          // eslint-disable-next-line @next/next/no-img-element -- photos come from the API host
          <img src={v.photos[0]} alt={`${v.make} ${v.model}`} className="h-full w-full object-cover" />
        )}
      </div>
      <div className="flex flex-1 flex-col gap-1 p-4">
        <h3 className="font-semibold">
          {v.make} {v.model} {v.year ?? ""}
        </h3>
        <p className="text-sm text-zinc-500">
          {c.category[v.category as keyof typeof c.category]} · {c.transmission[v.transmission as keyof typeof c.transmission]} ·{" "}
          {fill(t.site.seats, { n: v.seats })}
        </p>
        <p className="text-sm text-zinc-500">
          {v.km_limit_per_day ? fill(t.site.kmPerDay, { km: v.km_limit_per_day }) : t.site.unlimitedKm}
        </p>
        <div className="mt-auto flex flex-col gap-0.5 pt-2">
          {vehiclePrices(v, t.site).map((p) => (
            <p key={p.label} className="text-lg font-semibold">
              {formatLKR(p.cents)}{" "}
              <span className="text-sm font-normal text-zinc-500">
                {t.site.perDay} · {p.label}
              </span>
            </p>
          ))}
        </div>
      </div>
    </Link>
  );
}
