"use client";

import Link from "next/link";
import { useState } from "react";

import { Alert, apiErrors, Badge, Button, Card, Field, Input, Loading } from "@/components/admin/ui";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDateTime, formatKm, formatLKR, rupeesToCents } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { TRIP_TONE } from "./trips";
import type { DriverTrip } from "./types";

export function TripDetail({ reference }: { reference: string }) {
  const { t, href, lang, request } = useAdmin();
  const d = t.driver;
  const { data, error, reload } = useResource<DriverTrip>(`/driver/trips/${reference}/`);
  const [km, setKm] = useState("");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ tone: "red" | "green"; text: string } | null>(null);

  async function act(path: string, body: unknown, done?: string) {
    setBusy(true);
    setMessage(null);
    try {
      await request(`/driver/trips/${reference}/${path}`, { method: "POST", body });
      setKm("");
      setAmount("");
      if (done) setMessage({ tone: "green", text: done });
      reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setMessage({ tone: "red", text: Object.values(r.fields)[0] ?? r.general ?? t.auth.genericError });
    } finally {
      setBusy(false);
    }
  }

  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  const trip = data;
  const row = (label: string, value: React.ReactNode) => (
    <>
      <dt className="text-zinc-500">{label}</dt>
      <dd className="font-medium">{value}</dd>
    </>
  );

  return (
    <div className="flex flex-col gap-4">
      <Link href={href("")} className="text-sm text-zinc-500">
        ← {d.back}
      </Link>
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">{trip.reference}</h1>
        <Badge tone={TRIP_TONE[trip.status]}>{trip.status_display}</Badge>
      </div>
      {message && <Alert tone={message.tone}>{message.text}</Alert>}

      <Card>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          {row(d.pickup, formatDateTime(trip.start_at, lang))}
          {row(d.return, formatDateTime(trip.end_at, lang))}
          {trip.pickup_location && row(d.pickupLocation, trip.pickup_location)}
          {trip.dropoff_location && row(d.dropoffLocation, trip.dropoff_location)}
          {row(d.vehicle, `${trip.vehicle.registration_no} · ${trip.vehicle.make} ${trip.vehicle.model}`)}
          {row(d.includedKm, trip.included_km ? formatKm(trip.included_km) : d.unlimited)}
          {trip.start_odometer_km !== null && row(d.startOdo, formatKm(trip.start_odometer_km))}
          {trip.end_odometer_km !== null && row(d.endOdo, formatKm(trip.end_odometer_km))}
          {row(d.customer, trip.customer.name || "-")}
          {trip.customer_note && row(d.note, <span className="whitespace-pre-line font-normal">{trip.customer_note}</span>)}
        </dl>
        {trip.customer.phone && (
          <a href={`tel:${trip.customer.phone}`} className="mt-4 flex items-center justify-center gap-2 rounded-lg border border-zinc-300 py-2.5 font-medium">
            📞 {d.call} {trip.customer.phone}
          </a>
        )}
      </Card>

      {trip.status === "confirmed" && (
        <Card title={d.startTrip}>
          {trip.can_start ? (
            <>
              <p className="mb-3 text-sm text-zinc-600">{d.startHint}</p>
              <p className="mb-2 text-xs text-zinc-500">{fill(d.lastOdometer, { km: formatKm(trip.vehicle.odometer_km) })}</p>
              <Field label={d.odometer}>
                <Input type="number" inputMode="numeric" min={0} value={km} onChange={(e) => setKm(e.target.value)} />
              </Field>
              <Button className="mt-3 w-full py-3" disabled={busy || !km} onClick={() => void act("start/", { odometer_km: km })}>
                {d.startTrip}
              </Button>
            </>
          ) : (
            <p className="text-sm text-zinc-600">{d.startLater}</p>
          )}
        </Card>
      )}

      {trip.can_complete && (
        <Card title={d.completeTrip}>
          <p className="mb-3 text-sm text-zinc-600">{d.completeHint}</p>
          <Field label={d.odometer}>
            <Input type="number" inputMode="numeric" min={trip.start_odometer_km ?? 0} value={km} onChange={(e) => setKm(e.target.value)} />
          </Field>
          <Button className="mt-3 w-full py-3" disabled={busy || !km} onClick={() => void act("complete/", { odometer_km: km })}>
            {d.completeTrip}
          </Button>
        </Card>
      )}

      {trip.status !== "confirmed" && (
        <Card title={d.balance}>
          {trip.balance_cents > 0 ? (
            <>
              <p className="mb-3 text-2xl font-semibold">{formatLKR(trip.balance_cents)}</p>
              <Field label={d.amount}>
                <Input type="number" inputMode="decimal" min={0} step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} />
              </Field>
              <Button
                tone="secondary"
                className="mt-3 w-full py-3"
                disabled={busy || !amount}
                onClick={() => void act("collect/", { amount_cents: rupeesToCents(amount) }, d.collected)}
              >
                {d.collect}
              </Button>
            </>
          ) : (
            <p className="text-sm text-green-700">{d.paidInFull}</p>
          )}
        </Card>
      )}
    </div>
  );
}
