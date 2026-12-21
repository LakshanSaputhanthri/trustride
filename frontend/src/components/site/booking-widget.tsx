"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert, apiErrors, Button, Checkbox, Field, Input, Textarea } from "@/components/admin/ui";
import { ApiError, type PublicVehicle } from "@/lib/api";
import { bff } from "@/lib/bff";
import { formatLKR, localInputToIso } from "@/lib/format";
import { fill, type Dictionary } from "@/lib/i18n";

type Quote = {
  days: number;
  rental_cents: number;
  driver_cents: number;
  total_cents: number;
  advance_due_cents: number;
  deposit_cents: number;
  included_km: number | null;
  extra_km_rate_cents: number;
};
type QuoteResponse = { quote: Quote; available: boolean; bookable: boolean; with_driver: boolean; problems: Record<string, string> };

export function BookingWidget({ vehicle, lang, t }: { vehicle: PublicVehicle; lang: string; t: Dictionary }) {
  const b = t.booking;
  const router = useRouter();
  const params = useSearchParams();
  const [start, setStart] = useState(params.get("start") ?? "");
  const [end, setEnd] = useState(params.get("end") ?? "");
  const [withDriver, setWithDriver] = useState(vehicle.driver_option === "required" || params.get("driver") === "1");
  const [pickup, setPickup] = useState(params.get("pickup") ?? "");
  const [note, setNote] = useState("");
  const [quote, setQuote] = useState<{ key: string; data: QuoteResponse } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const pathname = usePathname();
  // Booking needs a customer login: undefined = checking.
  const [loggedIn, setLoggedIn] = useState<boolean | undefined>(undefined);
  useEffect(() => {
    let cancelled = false;
    bff("/auth/me/").then(
      () => !cancelled && setLoggedIn(true),
      () => !cancelled && setLoggedIn(false),
    );
    return () => {
      cancelled = true;
    };
  }, []);

  const key = start && end ? `${start}|${end}|${withDriver}` : null;

  useEffect(() => {
    if (!key) return;
    let cancelled = false;
    const timer = setTimeout(() => {
      bff<QuoteResponse>("/public/quote/", {
        body: { vehicle: vehicle.id, start_at: localInputToIso(start), end_at: localInputToIso(end), with_driver: withDriver },
        locale: lang,
      }).then(
        (data) => !cancelled && setQuote({ key, data }),
        () => {},
      );
    }, 300);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [key, start, end, withDriver, vehicle.id, lang]);

  const current = quote && quote.key === key ? quote.data : null;
  const q = current?.quote;

  async function submit() {
    setBusy(true);
    setError(null);
    const details = {
      vehicle: vehicle.id,
      start_at: localInputToIso(start),
      end_at: localInputToIso(end),
      with_driver: withDriver,
      pickup_location: pickup,
      customer_note: note,
    };
    try {
      const booking = await bff<{ reference: string }>("/my/bookings/", { body: details, locale: lang });
      router.push(`/${lang}/my/bookings/${booking.reference}`);
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setLoggedIn(false);
        return;
      }
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  // Where login/sign-up return to: this vehicle, with the dates already filled in.
  const back = `${pathname.replace(/^\/site\/[^/]+/, "")}?${new URLSearchParams({ start, end, driver: withDriver ? "1" : "0", pickup })}`;

  const problem = current && !current.bookable ? Object.values(current.problems)[0] ?? b.notAvailable : null;

  return (
    <div className="flex flex-col gap-4 rounded-xl border border-zinc-200 bg-white p-5">
      <div className="grid grid-cols-2 gap-3">
        <Field label={b.pickup}>
          <Input type="datetime-local" value={start} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field label={b.return}>
          <Input type="datetime-local" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
        </Field>
      </div>
      {vehicle.driver_option === "optional" && (
        <Checkbox label={`${b.withDriver} (${formatLKR(vehicle.daily_rate_with_driver_cents)} / ${t.site.perDay})`} checked={withDriver} onChange={(e) => setWithDriver(e.target.checked)} />
      )}
      {vehicle.driver_option === "required" && <p className="text-sm text-zinc-600">{b.driverRequired}</p>}
      <Field label={b.pickupLocation}>
        <Input value={pickup} onChange={(e) => setPickup(e.target.value)} maxLength={200} />
      </Field>
      <Field label={b.note}>
        <Textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>

      {loggedIn === false && (
        <div className="flex flex-col gap-2 rounded-lg bg-zinc-50 p-3 text-sm">
          <p className="font-medium">{t.account.loginToBook}</p>
          <div className="flex flex-wrap gap-3">
            <Link href={`/${lang}/login?next=${encodeURIComponent(back)}`} className="brand-bg rounded-lg px-4 py-2 font-medium">
              {t.auth.logIn}
            </Link>
            <Link href={`/${lang}/signup?next=${encodeURIComponent(back)}`} className="rounded-lg border border-zinc-300 bg-white px-4 py-2 font-medium">
              {t.account.signUp}
            </Link>
          </div>
        </div>
      )}

      {key && !current && <p className="text-sm text-zinc-500">{b.checking}</p>}
      {q && (
        <dl className="grid grid-cols-[1fr_auto] gap-y-1 border-t border-zinc-100 pt-3 text-sm">
          <dt>
            {b.rental} · {fill(b.days, { n: q.days })}
          </dt>
          <dd className="text-right">{formatLKR(q.rental_cents)}</dd>
          {q.driver_cents > 0 && (
            <>
              <dt>{b.driverFee}</dt>
              <dd className="text-right">{formatLKR(q.driver_cents)}</dd>
            </>
          )}
          <dt className="font-semibold">{b.total}</dt>
          <dd className="text-right font-semibold">{formatLKR(q.total_cents)}</dd>
          <dt className="text-zinc-600">{b.advance}</dt>
          <dd className="text-right text-zinc-600">{formatLKR(q.advance_due_cents)}</dd>
          {q.deposit_cents > 0 && (
            <>
              <dt className="text-zinc-600">{b.deposit}</dt>
              <dd className="text-right text-zinc-600">{formatLKR(q.deposit_cents)}</dd>
            </>
          )}
          <dt className="col-span-2 pt-1 text-xs text-zinc-500">
            {q.included_km ? fill(b.includedKm, { km: q.included_km, rate: formatLKR(q.extra_km_rate_cents) }) : b.unlimitedKm}
          </dt>
        </dl>
      )}
      {problem && <Alert>{problem}</Alert>}
      {error && <Alert>{error}</Alert>}
      <Button
        tone="brand"
        disabled={!current?.bookable || busy || !loggedIn}
        onClick={() => void submit()}
      >
        {b.continue}
      </Button>
    </div>
  );
}
