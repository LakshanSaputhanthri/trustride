"use client";

import Link from "next/link";
import { useState } from "react";

import { Alert, Badge, Empty, Loading } from "@/components/admin/ui";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { fill } from "@/lib/i18n";

import type { DriverMe, DriverTrip } from "./types";

export const TRIP_TONE = { confirmed: "blue", ongoing: "green", completed: "zinc" } as const;

export function TripList() {
  const { t, href, lang } = useAdmin();
  const d = t.driver;
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const { data, error } = useResource<Page<DriverTrip>>(`/driver/trips/?scope=${scope}`);
  const me = useResource<DriverMe>("/driver/me/").data;

  return (
    <div className="flex flex-col gap-4">
      {me && me.licence_status !== "ok" && (
        <Link href={href("/profile")}>
          <Alert>{fill(d.licenceStatus[me.licence_status], { days: me.licence_days_left ?? 0 })}</Alert>
        </Link>
      )}
      {me && me.trips_today > 0 && <p className="text-sm font-medium">{fill(d.tripsToday, { n: me.trips_today })}</p>}
      <div className="grid grid-cols-2 rounded-lg bg-zinc-200 p-1 text-sm font-medium">
        {(["upcoming", "past"] as const).map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setScope(s)}
            className={`rounded-md py-1.5 ${scope === s ? "bg-white shadow-sm" : "text-zinc-600"}`}
          >
            {d[s]}
          </button>
        ))}
      </div>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty>{d.noTrips}</Empty>
      ) : (
        <ul className="flex flex-col gap-3">
          {data.results.map((trip) => (
            <li key={trip.reference}>
              <Link href={href(`/trips/${trip.reference}`)} className="block rounded-xl border border-zinc-200 bg-white p-4 active:bg-zinc-50">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-semibold">{formatDateTime(trip.start_at, lang)}</p>
                    <p className="text-sm text-zinc-600">→ {formatDateTime(trip.end_at, lang)}</p>
                  </div>
                  <Badge tone={TRIP_TONE[trip.status]}>{trip.status_display}</Badge>
                </div>
                <p className="mt-2 text-sm">
                  <span className="font-medium">{trip.vehicle.registration_no}</span> · {trip.vehicle.make} {trip.vehicle.model}
                </p>
                <p className="text-sm text-zinc-600">
                  {[trip.customer.name, trip.pickup_location].filter(Boolean).join(" · ")}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
