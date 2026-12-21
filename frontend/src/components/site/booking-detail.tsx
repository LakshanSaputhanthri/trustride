"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { Alert, apiErrors, Badge, Button, Card, Field, Input, Loading } from "@/components/admin/ui";
import { ApiError, type PublicBookingSettings } from "@/lib/api";
import { bff } from "@/lib/bff";
import { formatDateTime, formatLKR } from "@/lib/format";
import { fill, type Dictionary } from "@/lib/i18n";

import { Stars } from "./home-sections";
import { STATUS_TONE, type CustomerBooking } from "./types";

export function BookingDetail({
  reference,
  lang,
  t,
  guestKey,
}: {
  reference: string;
  lang: string;
  t: Dictionary;
  /** The secret key from the booking's private link (SMS). Without it, the logged-in customer's booking. */
  guestKey?: string;
}) {
  const b = t.booking;
  const router = useRouter();
  const api = (action = "") =>
    guestKey !== undefined
      ? `/public/bookings/${reference}/${action}?key=${encodeURIComponent(guestKey)}`
      : `/my/bookings/${reference}/${action}`;
  const [booking, setBooking] = useState<CustomerBooking | null>(null);
  const [settings, setSettings] = useState<PublicBookingSettings | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onLoadError = useCallback(
    (err: unknown) => {
      if (guestKey === undefined && err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        router.replace(`/${lang}/login?next=${encodeURIComponent(`/${lang}/my/bookings/${reference}`)}`);
      } else setError(guestKey !== undefined ? t.booking.linkInvalid : t.auth.genericError);
    },
    [guestKey, router, lang, reference, t.booking.linkInvalid, t.auth.genericError],
  );

  const load = useCallback(
    () => bff<CustomerBooking>(api(), { locale: lang }).then(setBooking, onLoadError),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- api() only depends on reference and guestKey
    [reference, guestKey, lang, onLoadError],
  );

  useEffect(() => {
    let cancelled = false;
    bff<CustomerBooking>(api(), { locale: lang }).then(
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
    // eslint-disable-next-line react-hooks/exhaustive-deps -- api() only depends on reference and guestKey
  }, [reference, guestKey, lang, onLoadError]);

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

  // While the company still has to act (check the slip, confirm), refresh now and then,
  // so the page turns to "confirmed" by itself.
  const waiting = !!booking && ["draft", "pending_payment", "payment_review", "pending_approval"].includes(booking.status);
  useEffect(() => {
    if (!waiting) return;
    const id = setInterval(() => void load(), 15000);
    const onFocus = () => void load();
    window.addEventListener("focus", onFocus);
    return () => {
      clearInterval(id);
      window.removeEventListener("focus", onFocus);
    };
  }, [waiting, load]);

  async function run(fn: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  const uploadSlip = (file: File) =>
    run(async () => {
      const fd = new FormData();
      fd.set("slip", file);
      setBooking(await bff<CustomerBooking>(api("bank_slip/"), { body: fd, locale: lang }));
    });

  // Once money is in, cancelling only sends a request: staff finish it.
  const asRequest = !!booking && (booking.paid_cents > 0 || !["draft", "pending_payment"].includes(booking.status));
  const cancel = () => {
    if (!window.confirm(asRequest ? b.requestCancelConfirm : b.cancelConfirm)) return;
    void run(async () => setBooking(await bff<CustomerBooking>(api("cancel/"), { method: "POST", locale: lang })));
  };

  if (error && !booking) return <Alert>{error}</Alert>;
  if (!booking) return <Loading />;

  const status = b.statuses[booking.status as keyof typeof b.statuses];
  const due = booking.advance_due_cents - booking.paid_cents;

  return (
    <div className="flex w-full max-w-3xl flex-col gap-5">
      {guestKey !== undefined ? (
        <p className="rounded-lg bg-zinc-50 px-3 py-2 text-sm text-zinc-600 print:hidden">{b.guestLinkHint}</p>
      ) : (
        <Link href={`/${lang}/my/bookings`} className="text-sm text-zinc-500 hover:underline print:hidden">
          ← {t.site.myBookings}
        </Link>
      )}
      <p className="hidden text-sm text-zinc-500 print:block">
        {b.receiptTitle} · {formatDateTime(new Date().toISOString(), lang)}
      </p>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{fill(b.reference, { ref: booking.reference })}</h1>
        <Badge tone={STATUS_TONE[booking.status]}>{status}</Badge>
      </div>
      {!booking.cancel_requested_at && <StatusBanner booking={booking} t={t} lang={lang} />}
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
        <Card title={b.payTitle} className="print:hidden">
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
          <div className="flex flex-col gap-3 rounded-lg border border-zinc-200 p-4 text-sm">
            <p className="font-medium">{b.payBank}</p>
            {settings.bank_transfer_details ? (
              <>
                <p>{fill(b.bankDetails, { amount: formatLKR(due) })}</p>
                <pre className="whitespace-pre-wrap rounded bg-zinc-50 p-2 font-sans">{settings.bank_transfer_details}</pre>
              </>
            ) : (
              <p className="text-zinc-600">{b.payContactUs}</p>
            )}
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
        </Card>
      )}

      {booking.payments.length > 0 && (
        <Card
          title={b.payments}
          actions={
            booking.paid_cents > 0 && (
              <button type="button" className="text-sm font-medium underline print:hidden" onClick={() => window.print()}>
                {b.printReceipt}
              </button>
            )
          }
        >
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

      {(booking.can_review || booking.review) && <ReviewCard booking={booking} path={api("review/")} t={t} lang={lang} onSaved={setBooking} />}

      {booking.cancel_requested_at && !["cancelled", "expired"].includes(booking.status) && (
        <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-800">
          {fill(b.cancelRequested, { time: formatDateTime(booking.cancel_requested_at, lang) })}
          {booking.refund_due_cents > 0 && <> {fill(b.refundExpected, { amount: formatLKR(booking.refund_due_cents) })}</>}
        </p>
      )}

      {booking.can_cancel && (
        <div className="flex flex-col items-start gap-1 print:hidden">
          <Button tone="danger" disabled={busy} onClick={cancel}>
            {asRequest ? b.requestCancel : b.cancel}
          </Button>
          {settings && <p className="text-xs text-zinc-500">{fill(b.cancelPolicy, { days: settings.free_cancellation_days })}</p>}
        </div>
      )}

    </div>
  );
}

/** What happens next, in plain words, for the booking's current state. */
function StatusBanner({ booking, t, lang }: { booking: CustomerBooking; t: Dictionary; lang: string }) {
  const b = t.booking;
  const when = formatDateTime(booking.start_at, lang);
  if (booking.status === "confirmed")
    return (
      <div className="rounded-xl border border-green-200 bg-green-50 px-4 py-3 text-green-800">
        <p className="font-semibold">✓ {b.confirmedTitle}</p>
        <p className="text-sm">{fill(b.confirmedText, { time: when })}</p>
      </div>
    );
  if (booking.status === "payment_review")
    return <p className="rounded-lg bg-blue-50 px-3 py-2 text-sm text-blue-800">{b.slipUploaded}</p>;
  if (booking.status === "pending_approval")
    return <p className="rounded-lg bg-blue-50 px-3 py-2 text-sm text-blue-800">{b.awaitingApproval}</p>;
  return null;
}

function ReviewCard({
  booking,
  path,
  t,
  lang,
  onSaved,
}: {
  booking: CustomerBooking;
  path: string;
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
      const res = await bff<CustomerBooking>(path, {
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
    <Card title={b.rateTitle} className="print:hidden">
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
