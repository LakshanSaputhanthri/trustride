"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { Alert, apiErrors, Badge, Button, Card, Field, Input, Loading } from "@/components/admin/ui";
import { ApiError, type PublicBookingSettings } from "@/lib/api";
import { bff } from "@/lib/bff";
import { formatDateTime, formatLKR } from "@/lib/format";
import { fill, type Dictionary } from "@/lib/i18n";

import { Stars } from "./home-sections";
import { STATUS_TONE, type CustomerBooking } from "./types";

const DEV_PAYMENTS = process.env.NEXT_PUBLIC_DEV_PAYMENTS === "1";
type PayHereForm = { action: string; fields: Record<string, string> };

export function BookingDetail({ reference, lang, t }: { reference: string; lang: string; t: Dictionary }) {
  const b = t.booking;
  const params = useSearchParams();
  const router = useRouter();
  const [booking, setBooking] = useState<CustomerBooking | null>(null);
  const [settings, setSettings] = useState<PublicBookingSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(params.get("payment") === "cancelled" ? b.paymentCancelled : null);
  const [busy, setBusy] = useState(false);
  const [needProfile, setNeedProfile] = useState(false);
  const [devOrder, setDevOrder] = useState<string | null>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const [payForm, setPayForm] = useState<PayHereForm | null>(null);

  const onLoadError = useCallback(
    (err: unknown) => {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace(`/${lang}/login?next=${encodeURIComponent(`/${lang}/my/bookings/${reference}`)}`);
      } else setError(t.auth.genericError);
    },
    [router, lang, reference, t.auth.genericError],
  );

  const load = useCallback(
    () => bff<CustomerBooking>(`/my/bookings/${reference}/`, { locale: lang }).then(setBooking, onLoadError),
    [reference, lang, onLoadError],
  );

  useEffect(() => {
    let cancelled = false;
    bff<CustomerBooking>(`/my/bookings/${reference}/`, { locale: lang }).then(
      (data) => !cancelled && setBooking(data),
      (err) => !cancelled && onLoadError(err),
    );
    bff<PublicBookingSettings>("/public/booking-settings/").then(
      (data) => !cancelled && setSettings(data),
      () => {},
    );
    return () => {
      cancelled = true;
    };
  }, [reference, lang, onLoadError]);

  // Back from PayHere: the payment is confirmed server-to-server, so poll briefly
  // while the booking still waits for it.
  const returning = params.get("payment") === "return";
  const waiting = returning && booking?.status === "pending_payment";
  useEffect(() => {
    if (!waiting) return;
    let tries = 0;
    const id = setInterval(() => {
      tries += 1;
      if (tries > 20) clearInterval(id);
      else void load();
    }, 3000);
    return () => clearInterval(id);
  }, [waiting, load]);

  // Unpaid draft: count down to its expiry; at zero, stop offering payment and reload.
  const expiresAt = booking?.status === "draft" ? booking.draft_expires_at : null;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!expiresAt) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [expiresAt]);
  const msLeft = expiresAt ? new Date(expiresAt).getTime() - now : null;
  const draftExpired = msLeft !== null && msLeft <= 0;
  useEffect(() => {
    if (draftExpired) void load();
  }, [draftExpired, load]);

  // Submit the PayHere form once it is rendered.
  useEffect(() => {
    if (payForm) formRef.current?.submit();
  }, [payForm]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      if (r.fields.email) setNeedProfile(true);
      setError(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  const payOnline = () =>
    run(async () => {
      const res = await bff<CustomerBooking & { payhere: PayHereForm }>(`/my/bookings/${reference}/pay_online/`, {
        method: "POST",
        locale: lang,
      });
      setBooking(res);
      if (DEV_PAYMENTS) setDevOrder(res.payhere.fields.order_id);
      else {
        setNotice(b.redirecting);
        setPayForm(res.payhere);
      }
    });

  const simulate = () =>
    run(async () => {
      await bff(`/payments/payhere/simulate/${devOrder}/`, { method: "POST" });
      setDevOrder(null);
      await load();
    });

  const uploadSlip = (file: File) =>
    run(async () => {
      const fd = new FormData();
      fd.set("slip", file);
      setBooking(await bff<CustomerBooking>(`/my/bookings/${reference}/bank_slip/`, { body: fd, locale: lang }));
      setNotice(b.slipUploaded);
    });

  // Once money is in, cancelling only sends a request: staff finish it.
  const asRequest = !!booking && (booking.paid_cents > 0 || !["draft", "pending_payment"].includes(booking.status));
  const cancel = () => {
    if (!window.confirm(asRequest ? b.requestCancelConfirm : b.cancelConfirm)) return;
    void run(async () => setBooking(await bff<CustomerBooking>(`/my/bookings/${reference}/cancel/`, { method: "POST", locale: lang })));
  };

  if (error && !booking) return <Alert>{error}</Alert>;
  if (!booking) return <Loading />;

  const status = b.statuses[booking.status as keyof typeof b.statuses];
  const due = booking.advance_due_cents - booking.paid_cents;

  return (
    <div className="flex w-full max-w-3xl flex-col gap-5">
      <Link href={`/${lang}/my/bookings`} className="text-sm text-zinc-500 hover:underline">
        ← {t.site.myBookings}
      </Link>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{fill(b.reference, { ref: booking.reference })}</h1>
        <Badge tone={STATUS_TONE[booking.status]}>{status}</Badge>
      </div>
      {returning && booking.status === "pending_payment" && <Alert tone="green">{b.checkingPayment}</Alert>}
      {notice && <Alert tone="green">{notice}</Alert>}
      {error && <Alert>{error}</Alert>}

      <Card>
        <div className="flex flex-wrap gap-5">
          {booking.vehicle.photo && (
            // eslint-disable-next-line @next/next/no-img-element -- photos come from the API host
            <img src={booking.vehicle.photo} alt="" className="h-28 w-40 rounded-lg object-cover" />
          )}
          <div className="flex flex-col gap-1 text-sm">
            <p className="text-base font-semibold">
              {booking.vehicle.make} {booking.vehicle.model} {booking.vehicle.year ?? ""}
            </p>
            <p>
              {b.pickup}: <strong>{formatDateTime(booking.start_at, lang)}</strong>
            </p>
            <p>
              {b.return}: <strong>{formatDateTime(booking.end_at, lang)}</strong>
            </p>
            {booking.pickup_location && (
              <p>
                {b.pickupLocation}: {booking.pickup_location}
              </p>
            )}
            {booking.with_driver && <p>{b.withDriver}</p>}
            {booking.driver && <p className="font-medium">{fill(b.driver, booking.driver)}</p>}
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-[1fr_auto] gap-y-1 border-t border-zinc-100 pt-3 text-sm">
          <dt>
            {b.rental} · {fill(b.days, { n: booking.days })}
          </dt>
          <dd className="text-right">{formatLKR(booking.rental_cents)}</dd>
          {booking.driver_cents > 0 && (
            <>
              <dt>{b.driverFee}</dt>
              <dd className="text-right">{formatLKR(booking.driver_cents)}</dd>
            </>
          )}
          <dt className="font-semibold">{b.total}</dt>
          <dd className="text-right font-semibold">{formatLKR(booking.grand_total_cents)}</dd>
          <dt>{b.paid}</dt>
          <dd className="text-right">{formatLKR(booking.paid_cents)}</dd>
          <dt>{b.balance}</dt>
          <dd className="text-right">{formatLKR(booking.balance_cents)}</dd>
          {booking.refund_due_cents > 0 && (
            <>
              <dt className="text-green-700">{b.refundDue}</dt>
              <dd className="text-right text-green-700">{formatLKR(booking.refund_due_cents)}</dd>
            </>
          )}
          {booking.deposit_cents > 0 && (
            <>
              <dt className="text-zinc-500">{b.deposit}</dt>
              <dd className="text-right text-zinc-500">{formatLKR(booking.deposit_cents)}</dd>
            </>
          )}
        </dl>
      </Card>

      {(draftExpired || booking.status === "expired") && (
        <Card>
          <p className="mb-3 text-sm text-red-700">{b.draftExpired}</p>
          <Link href={`/${lang}/vehicles/${booking.vehicle.id}`} className="text-sm font-medium underline">
            {b.bookAgain}
          </Link>
        </Card>
      )}

      {booking.can_pay && settings && !draftExpired && (
        <Card title={b.payTitle}>
          {msLeft !== null && msLeft > 0 && (
            <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-sm font-medium text-amber-800" role="timer" aria-live="off">
              {fill(b.draftTimer, {
                time: `${Math.floor(msLeft / 60000)}:${String(Math.floor((msLeft % 60000) / 1000)).padStart(2, "0")}`,
              })}
            </p>
          )}
          <p className="mb-2 text-sm text-zinc-600">{b.payHint}</p>
          <p className="mb-4 text-lg font-semibold">{formatLKR(due)}</p>
          {booking.hold_until && booking.status === "pending_payment" && (
            <p className="mb-4 text-sm text-amber-700">{fill(b.holdUntil, { time: formatDateTime(booking.hold_until, lang) })}</p>
          )}
          {needProfile && <ProfileForm t={t} lang={lang} onSaved={() => setNeedProfile(false)} />}
          <div className="grid gap-4 md:grid-cols-2">
            {settings.payhere_enabled && (
              <div className="flex flex-col gap-2 rounded-lg border border-zinc-200 p-4">
                <Button tone="brand" disabled={busy} onClick={() => void payOnline()}>
                  {b.payOnline}
                </Button>
                {devOrder && (
                  <Button tone="secondary" disabled={busy} onClick={() => void simulate()}>
                    {b.simulate}
                  </Button>
                )}
              </div>
            )}
            {settings.bank_transfer_details && (
              <div className="flex flex-col gap-2 rounded-lg border border-zinc-200 p-4 text-sm">
                <p className="font-medium">{b.payBank}</p>
                <p>{fill(b.bankDetails, { amount: formatLKR(due) })}</p>
                <pre className="whitespace-pre-wrap rounded bg-zinc-50 p-2 font-sans">{settings.bank_transfer_details}</pre>
                <Field label={b.uploadSlip} hint={b.slipHint}>
                  <Input
                    type="file"
                    accept="image/jpeg,image/png,image/webp,application/pdf"
                    disabled={busy}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      if (file) void uploadSlip(file);
                      e.target.value = "";
                    }}
                  />
                </Field>
              </div>
            )}
          </div>
        </Card>
      )}

      {booking.payments.length > 0 && (
        <Card title={b.payments}>
          <ul className="divide-y divide-zinc-100 text-sm">
            {booking.payments.map((p) => (
              <li key={p.id} className="flex justify-between gap-3 py-2">
                <span>
                  {p.kind_display} · {p.method_display}
                  <span className="block text-xs text-zinc-500">{formatDateTime(p.created_at, lang)}</span>
                </span>
                <span className="text-right">
                  {formatLKR(p.amount_cents)}
                  <span className="block text-xs text-zinc-500">{p.status_display}</span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {(booking.can_review || booking.review) && <ReviewCard booking={booking} t={t} lang={lang} onSaved={setBooking} />}

      {booking.cancel_requested_at && !["cancelled", "expired"].includes(booking.status) && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {fill(b.cancelRequested, { time: formatDateTime(booking.cancel_requested_at, lang) })}
          {booking.refund_due_cents > 0 && <> {fill(b.refundExpected, { amount: formatLKR(booking.refund_due_cents) })}</>}
        </p>
      )}

      {booking.can_cancel && (
        <div className="flex flex-col items-start gap-1">
          <Button tone="danger" disabled={busy} onClick={cancel}>
            {asRequest ? b.requestCancel : b.cancel}
          </Button>
          {settings && <p className="text-xs text-zinc-500">{fill(b.cancelPolicy, { hours: settings.free_cancellation_hours })}</p>}
        </div>
      )}

      {payForm && (
        <form ref={formRef} method="post" action={payForm.action} className="hidden">
          {Object.entries(payForm.fields).map(([k, v]) => (
            <input key={k} type="hidden" name={k} value={v} />
          ))}
        </form>
      )}
    </div>
  );
}

function ProfileForm({ t, lang, onSaved }: { t: Dictionary; lang: string; onSaved: () => void }) {
  const [error, setError] = useState<string | null>(null);
  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    try {
      await bff("/my/profile/", { method: "PATCH", body: { full_name: fd.get("full_name"), email: fd.get("email") }, locale: lang });
      onSaved();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    }
  }
  return (
    <form onSubmit={submit} className="mb-4 flex flex-wrap items-end gap-3 rounded-lg bg-amber-50 p-3">
      <p className="w-full text-sm">{t.booking.profileNeeded}</p>
      <Field label={t.booking.fullName}>
        <Input name="full_name" required />
      </Field>
      <Field label={t.booking.email}>
        <Input name="email" type="email" required />
      </Field>
      <Button tone="brand" type="submit">{t.booking.save}</Button>
      {error && <p className="w-full text-sm text-red-600">{error}</p>}
    </form>
  );
}

function ReviewCard({
  booking,
  t,
  lang,
  onSaved,
}: {
  booking: CustomerBooking;
  t: Dictionary;
  lang: string;
  onSaved: (b: CustomerBooking) => void;
}) {
  const b = t.booking;
  const [rating, setRating] = useState(0);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);

  async function send() {
    setBusy(true);
    setError(null);
    try {
      const res = await bff<CustomerBooking>(`/my/bookings/${booking.reference}/review/`, {
        method: "POST",
        body: { rating, comment },
        locale: lang,
      });
      setSent(true);
      onSaved(res);
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  if (booking.review) {
    return (
      <Card title={b.yourReview}>
        {sent && <p className="mb-2 text-sm text-green-700">{b.rateThanks}</p>}
        <Stars rating={booking.review.rating} className="text-xl" />
        {booking.review.comment && <p className="mt-2 whitespace-pre-line text-zinc-700">{booking.review.comment}</p>}
        {booking.review.reply && (
          <p className="mt-3 rounded-lg bg-zinc-50 p-3 text-sm text-zinc-600">
            <span className="font-medium">{t.site.replyFrom}</span> {booking.review.reply}
          </p>
        )}
      </Card>
    );
  }
  return (
    <Card title={b.rateTitle}>
      <p className="mb-3 text-sm text-zinc-600">{b.rateHint}</p>
      <div className="mb-3 flex gap-1" role="radiogroup" aria-label={b.rateTitle}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            role="radio"
            aria-checked={rating === n}
            aria-label={`${n}/5`}
            onClick={() => setRating(n)}
            className={`text-3xl leading-none ${n <= rating ? "brand-text" : "text-zinc-300"}`}
          >
            ★
          </button>
        ))}
      </div>
      <label className="flex flex-col gap-1 text-sm">
        <span className="font-medium">{b.rateComment}</span>
        <textarea
          rows={3}
          maxLength={1000}
          value={comment}
          onChange={(e) => setComment(e.target.value)}
          className="rounded-lg border border-zinc-300 px-3 py-2"
        />
      </label>
      {error && <p className="mt-2 text-sm text-red-700">{error}</p>}
      <div className="mt-3">
        <Button tone="brand" disabled={busy || rating === 0} onClick={() => void send()}>
          {b.rateSend}
        </Button>
      </div>
    </Card>
  );
}
