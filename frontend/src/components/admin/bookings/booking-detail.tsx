"use client";

import Link from "next/link";
import { useState } from "react";

import { STATUS_TONE } from "@/components/site/types";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDateTime, formatKm, formatLKR, rupeesToCents } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Alert, apiErrors, Badge, Button, Card, Field, Input, Loading, PageHeader, Select, Textarea } from "../ui";
import type { AdminBooking, DriverOption } from "./types";

type Errors = { fields: Record<string, string>; general: string | null };

export function BookingDetail({ id }: { id: string }) {
  const { t, href, lang, request, isAdmin, openFile } = useAdmin();
  const b = t.bookings;
  const { data: booking, error, reload } = useResource<AdminBooking>(`/bookings/${id}/`);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<Errors | null>(null);
  const [done, setDone] = useState<AdminBooking | null>(null);

  const current = done && booking && done.id === booking.id ? done : booking;

  async function act(path: string, body: unknown = {}) {
    setBusy(true);
    setErrors(null);
    try {
      const res = await request<AdminBooking>(`/bookings/${id}/${path}`, { method: "POST", body });
      setDone(res);
      reload();
      return true;
    } catch (err) {
      setErrors(apiErrors(err, t.auth.genericError));
      return false;
    } finally {
      setBusy(false);
    }
  }

  if (error && !current) return <Alert>{t.auth.genericError}</Alert>;
  if (!current) return <Loading />;
  const bk = current;
  const s = bk.status;
  const statusLabel = t.booking.statuses[s as keyof typeof t.booking.statuses];
  const reviewable = bk.payments.filter((p) => p.status === "review");
  const paymentKind = bk.refund_due_cents > 0 ? "refund" : bk.paid_cents >= bk.advance_due_cents ? "balance" : "advance";
  const actionError = errors && (Object.values(errors.fields)[0] ?? errors.general);

  return (
    <>
      <PageHeader
        back={<Link href={href("/bookings")}>← {b.title}</Link>}
        title={`${bk.reference} · ${bk.vehicle_registration}`}
        actions={<Badge tone={STATUS_TONE[s]}>{statusLabel}</Badge>}
      />
      {bk.cancel_requested_at && !["cancelled", "expired"].includes(s) ? (
        <Alert>
          {fill(b.cancelRequestedOn, { time: formatDateTime(bk.cancel_requested_at, lang) })}
          {bk.cancel_request_reason && <span className="mt-1 block">“{bk.cancel_request_reason}”</span>}
          {bk.refund_due_cents > 0 && <span className="mt-1 block font-medium">{fill(t.booking.refundExpected, { amount: formatLKR(bk.refund_due_cents) })}</span>}
        </Alert>
      ) : (
        bk.needs_attention && <Alert>{bk.attention_note || b.needsAttention}</Alert>
      )}
      {actionError && (
        <div className="mt-3">
          <Alert>{actionError}</Alert>
        </div>
      )}

      <div className="mt-4 grid gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="flex flex-col gap-4">
          <Card title={b.trip}>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
              <dt className="text-zinc-500">{b.vehicle}</dt>
              <dd>
                <Link href={href(`/fleet/vehicles/${bk.vehicle.id}`)} className="underline">
                  {bk.vehicle_registration}
                </Link>{" "}
                · {bk.vehicle.make} {bk.vehicle.model}
              </dd>
              <dt className="text-zinc-500">{t.booking.pickup}</dt>
              <dd>{formatDateTime(bk.start_at, lang)}</dd>
              <dt className="text-zinc-500">{t.booking.return}</dt>
              <dd>
                {formatDateTime(bk.end_at, lang)} · {fill(t.booking.days, { n: bk.days })}
              </dd>
              {bk.pickup_location && (
                <>
                  <dt className="text-zinc-500">{t.booking.pickupLocation}</dt>
                  <dd>{bk.pickup_location}</dd>
                </>
              )}
              <dt className="text-zinc-500">{b.cols.driver}</dt>
              <dd>{bk.with_driver ? (bk.driver_name ?? b.noDriver) : "-"}</dd>
              {bk.start_odometer_km !== null && (
                <>
                  <dt className="text-zinc-500">{b.startOdo}</dt>
                  <dd>{formatKm(bk.start_odometer_km)}</dd>
                </>
              )}
              {bk.end_odometer_km !== null && (
                <>
                  <dt className="text-zinc-500">{b.endOdo}</dt>
                  <dd>{formatKm(bk.end_odometer_km)}</dd>
                </>
              )}
              <dt className="text-zinc-500">{b.source}</dt>
              <dd>{bk.source_display}</dd>
              {bk.customer_note && (
                <>
                  <dt className="text-zinc-500">{b.customerNote}</dt>
                  <dd className="whitespace-pre-line">{bk.customer_note}</dd>
                </>
              )}
              {bk.cancel_reason && (
                <>
                  <dt className="text-zinc-500">{b.cancelReason}</dt>
                  <dd>{bk.cancel_reason}</dd>
                </>
              )}
            </dl>
          </Card>

          <Card title={b.customer}>
            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
              <dt className="text-zinc-500">{b.customerName}</dt>
              <dd>{bk.customer.name || "-"}</dd>
              <dt className="text-zinc-500">{b.customerPhone}</dt>
              <dd>
                <a href={`tel:${bk.customer.phone}`} className="underline">
                  {bk.customer.phone}
                </a>
              </dd>
              <dt className="text-zinc-500">{b.customerEmail}</dt>
              <dd>{bk.customer.email || "-"}</dd>
              <dt className="text-zinc-500">{b.nic}</dt>
              <dd>{bk.customer.nic_or_passport || "-"}</dd>
              <dt className="text-zinc-500">{b.licence}</dt>
              <dd>{bk.customer.driving_licence_no || "-"}</dd>
            </dl>
            <CustomerLink link={bk.customer_link} />
          </Card>

          <Card title={b.money}>
            <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm">
              <dt>
                {t.booking.rental} · {fill(t.booking.days, { n: bk.days })} × {formatLKR(bk.daily_rate_cents)}
              </dt>
              <dd className="text-right">{formatLKR(bk.rental_cents)}</dd>
              {bk.driver_cents > 0 && (
                <>
                  <dt>{t.booking.driverFee}</dt>
                  <dd className="text-right">{formatLKR(bk.driver_cents)}</dd>
                </>
              )}
              {bk.extra_km_cents > 0 && (
                <>
                  <dt>{fill(b.extraKm, { km: bk.extra_km })}</dt>
                  <dd className="text-right">{formatLKR(bk.extra_km_cents)}</dd>
                </>
              )}
              {bk.extra_charges_cents > 0 && (
                <>
                  <dt>
                    {b.extraCharges}
                    {bk.extra_charges_note && ` · ${bk.extra_charges_note}`}
                  </dt>
                  <dd className="text-right">{formatLKR(bk.extra_charges_cents)}</dd>
                </>
              )}
              {bk.discount_cents > 0 && (
                <>
                  <dt>{b.discount}</dt>
                  <dd className="text-right">−{formatLKR(bk.discount_cents)}</dd>
                </>
              )}
              <dt className="font-semibold">{t.booking.total}</dt>
              <dd className="text-right font-semibold">{formatLKR(bk.grand_total_cents)}</dd>
              <dt className="text-zinc-600">{t.booking.advance}</dt>
              <dd className="text-right text-zinc-600">{formatLKR(bk.advance_due_cents)}</dd>
              <dt>{t.booking.paid}</dt>
              <dd className="text-right">{formatLKR(bk.paid_cents)}</dd>
              <dt className="font-medium">{t.booking.balance}</dt>
              <dd className="text-right font-medium">{formatLKR(bk.balance_cents)}</dd>
              {bk.refund_due_cents > 0 && (
                <>
                  <dt className="text-red-700">{t.booking.refundDue}</dt>
                  <dd className="text-right text-red-700">{formatLKR(bk.refund_due_cents)}</dd>
                </>
              )}
              {bk.deposit_cents > 0 && (
                <>
                  <dt className="text-zinc-500">{t.booking.deposit}</dt>
                  <dd className="text-right text-zinc-500">{formatLKR(bk.deposit_cents)}</dd>
                </>
              )}
            </dl>
            {bk.payments.length > 0 && (
              <ul className="mt-4 divide-y divide-zinc-100 border-t border-zinc-100 text-sm">
                {bk.payments.map((p) => (
                  <li key={p.id} className="flex justify-between gap-3 py-2">
                    <span>
                      {p.kind_display} · {p.method_display}
                      <span className="block text-xs text-zinc-500">
                        {formatDateTime(p.created_at, lang)}
                        {p.recorded_by_name && ` · ${fill(b.recordedBy, { name: p.recorded_by_name })}`}
                        {p.note && ` · ${p.note}`}
                      </span>
                      {p.slip_url && (
                        <button type="button" className="text-xs underline" onClick={() => openFile(p.slip_url!)}>
                          {b.viewSlip}
                        </button>
                      )}
                    </span>
                    <span className="text-right">
                      {formatLKR(p.amount_cents)}
                      <span className="block text-xs text-zinc-500">{p.status_display}</span>
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        <div className="flex flex-col gap-4">
          {reviewable.map((p) => (
            <SlipReview key={p.id} paymentId={p.id} amount={p.amount_cents} slipUrl={p.slip_url} busy={busy} act={act} />
          ))}

          {s === "pending_approval" && <ApproveCard bk={bk} busy={busy} act={act} />}
          {(s === "confirmed" || s === "ongoing") && bk.with_driver && <AssignDriverCard bk={bk} busy={busy} act={act} />}

          {s === "draft" && (
            <Card title={b.hold}>
              <p className="mb-3 text-sm text-zinc-600">{b.holdHint}</p>
              <Button disabled={busy} onClick={() => void act("hold/")}>
                {b.hold}
              </Button>
            </Card>
          )}
          {bk.hold_until && (s === "pending_payment" || s === "payment_review") && (
            <p className="text-sm text-amber-700">{fill(t.booking.holdUntil, { time: formatDateTime(bk.hold_until, lang) })}</p>
          )}

          {s === "confirmed" && <StartCard busy={busy} act={act} />}
          {["confirmed", "ongoing", "completed"].includes(s) && (
            <AgreementCard bk={bk} busy={busy} act={act} canRemove={s !== "completed" || isAdmin} />
          )}
          {s === "ongoing" && <CompleteCard busy={busy} act={act} />}

          {s !== "expired" && (
            <PaymentCard
              key={paymentKind}
              defaultKind={paymentKind}
              busy={busy}
              isAdmin={isAdmin}
              act={act}
            />
          )}

          <NotesCard bk={bk} request={request} />

          {["draft", "pending_payment", "payment_review", "pending_approval", "confirmed"].includes(s) && (
            <CancelCard busy={busy} act={act} />
          )}
        </div>
      </div>
    </>
  );
}

type Act = (path: string, body?: unknown) => Promise<boolean>;

/** The customer's private link to the booking: customers don't log in, so staff can resend it. */
function CustomerLink({ link }: { link: string }) {
  const { t } = useAdmin();
  const b = t.bookings;
  const [copied, setCopied] = useState(false);
  return (
    <div className="mt-3 border-t border-zinc-100 pt-3 text-sm">
      <p className="text-zinc-500">{b.customerLink}</p>
      <div className="mt-1 flex items-center gap-2">
        <input readOnly value={link} className="min-w-0 flex-1 truncate rounded border border-zinc-200 bg-zinc-50 px-2 py-1 text-xs" onFocus={(e) => e.target.select()} />
        <button
          type="button"
          className="shrink-0 text-xs font-medium underline"
          onClick={() => void navigator.clipboard.writeText(link).then(() => setCopied(true))}
        >
          {copied ? b.copied : b.copyLink}
        </button>
      </div>
      <p className="mt-1 text-xs text-zinc-500">{b.customerLinkHint}</p>
    </div>
  );
}

function SlipReview({ paymentId, amount, slipUrl, busy, act }: { paymentId: number; amount: number; slipUrl: string | null; busy: boolean; act: Act }) {
  const { t, openFile } = useAdmin();
  const b = t.bookings;
  const [note, setNote] = useState("");
  return (
    <Card title={b.reviewSlip}>
      <p className="mb-2 text-lg font-semibold">{formatLKR(amount)}</p>
      {slipUrl && (
        <Button tone="secondary" className="mb-3" onClick={() => openFile(slipUrl)}>
          {b.viewSlip}
        </Button>
      )}
      <Field label={b.rejectNote}>
        <Input value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <div className="mt-3 flex gap-2">
        <Button disabled={busy} onClick={() => void act(`payments/${paymentId}/review/`, { approve: true })}>
          {b.approveSlip}
        </Button>
        <Button tone="danger" disabled={busy} onClick={() => void act(`payments/${paymentId}/review/`, { approve: false, note })}>
          {b.rejectSlip}
        </Button>
      </div>
    </Card>
  );
}

function useDrivers(bk: AdminBooking) {
  const q = new URLSearchParams({ from: bk.start_at, to: bk.end_at, exclude_booking: String(bk.id) });
  return useResource<DriverOption[]>(`/bookings/drivers/?${q}`).data ?? [];
}

function DriverSelect({ bk, value, onChange }: { bk: AdminBooking; value: string; onChange: (v: string) => void }) {
  const { t } = useAdmin();
  const drivers = useDrivers(bk);
  return (
    <Select
      value={value}
      onChange={(e) => onChange(e.target.value)}
      placeholder={t.bookings.chooseDriver}
      options={drivers.map((d): [string, string] => [String(d.id), `${d.name || d.phone}${d.on_leave ? ` (${t.bookings.onLeave})` : d.available === false ? ` (${t.bookings.busy})` : ""}`])}
    />
  );
}

function ApproveCard({ bk, busy, act }: { bk: AdminBooking; busy: boolean; act: Act }) {
  const { t } = useAdmin();
  const [driver, setDriver] = useState(bk.driver ? String(bk.driver) : "");
  return (
    <Card title={t.bookings.approve}>
      <p className="mb-3 text-sm text-zinc-600">{t.bookings.approveHint}</p>
      {bk.with_driver && <DriverSelect bk={bk} value={driver} onChange={setDriver} />}
      <Button className="mt-3" disabled={busy} onClick={() => void act("approve/", { driver: driver || null })}>
        {t.bookings.approve}
      </Button>
    </Card>
  );
}

function AssignDriverCard({ bk, busy, act }: { bk: AdminBooking; busy: boolean; act: Act }) {
  const { t } = useAdmin();
  const [driver, setDriver] = useState(bk.driver ? String(bk.driver) : "");
  return (
    <Card title={t.bookings.assignDriver}>
      <DriverSelect bk={bk} value={driver} onChange={setDriver} />
      <Button className="mt-3" tone="secondary" disabled={busy || !driver} onClick={() => void act("assign_driver/", { driver })}>
        {t.bookings.assignDriver}
      </Button>
    </Card>
  );
}

const AGREEMENT_ACCEPT = "image/jpeg,image/png,image/webp,application/pdf";

/** Start the trip: odometer reading, plus photos of the signed agreement if they're ready. */
function StartCard({ busy, act }: { busy: boolean; act: Act }) {
  const { t } = useAdmin();
  const b = t.bookings;
  const [km, setKm] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  function start() {
    const fd = new FormData();
    fd.append("odometer_km", km);
    files.forEach((f) => fd.append("agreement", f));
    void act("start/", fd);
  }
  return (
    <Card title={b.start}>
      <Field label={b.odometer}>
        <Input type="number" min={0} value={km} onChange={(e) => setKm(e.target.value)} />
      </Field>
      <div className="mt-3">
        <Field label={b.agreementAtPickup} hint={b.agreementHint}>
          <input
            type="file"
            multiple
            accept={AGREEMENT_ACCEPT}
            className="block w-full text-sm"
            onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
          />
        </Field>
      </div>
      <Button className="mt-3" disabled={busy || !km} onClick={start}>
        {b.start}
      </Button>
    </Card>
  );
}

function AgreementCard({ bk, busy, act, canRemove }: { bk: AdminBooking; busy: boolean; act: Act; canRemove: boolean }) {
  const { t, lang, openFile } = useAdmin();
  const b = t.bookings;
  const [key, setKey] = useState(0); // resets the file input after an upload
  async function upload(list: FileList | null) {
    if (!list?.length) return;
    const fd = new FormData();
    Array.from(list).forEach((f) => fd.append("agreement", f));
    await act("agreement/", fd);
    setKey((k) => k + 1);
  }
  return (
    <Card title={b.agreement}>
      {bk.agreement_files.length === 0 ? (
        <p className="mb-3 text-sm text-zinc-500">{b.agreementNone}</p>
      ) : (
        <ul className="mb-3 divide-y divide-zinc-100 text-sm">
          {bk.agreement_files.map((f) => (
            <li key={f.id} className="flex items-center justify-between gap-3 py-2">
              <div className="min-w-0">
                <button type="button" className="truncate underline" onClick={() => openFile(f.url)}>
                  {f.name}
                </button>
                <p className="text-xs text-zinc-500">
                  {fill(b.agreementBy, { name: f.uploaded_by_name ?? "-", time: formatDateTime(f.created_at, lang) })}
                </p>
              </div>
              {canRemove && (
                <button
                  type="button"
                  className="shrink-0 text-xs text-red-700 underline disabled:opacity-50"
                  disabled={busy}
                  onClick={() => window.confirm(b.agreementRemoveConfirm) && void act(`agreement/${f.id}/remove/`)}
                >
                  {b.agreementRemove}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
      <label className="inline-flex cursor-pointer items-center rounded-lg border border-zinc-300 px-3 py-1.5 text-sm font-medium hover:bg-zinc-50">
        {b.agreementAdd}
        <input
          key={key}
          type="file"
          multiple
          accept={AGREEMENT_ACCEPT}
          className="sr-only"
          disabled={busy}
          onChange={(e) => void upload(e.target.files)}
        />
      </label>
      <p className="mt-2 text-xs text-zinc-500">{b.agreementHint}</p>
    </Card>
  );
}

function CompleteCard({ busy, act }: { busy: boolean; act: Act }) {
  const { t } = useAdmin();
  const b = t.bookings;
  const [f, setF] = useState({ km: "", extra: "", note: "", discount: "" });
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement>) => setF({ ...f, [k]: e.target.value });
  return (
    <Card title={b.complete}>
      <div className="flex flex-col gap-3">
        <Field label={b.endOdo}>
          <Input type="number" min={0} value={f.km} onChange={set("km")} />
        </Field>
        <Field label={`${b.extraCharges} (Rs.)`}>
          <Input type="number" min={0} step="0.01" value={f.extra} onChange={set("extra")} />
        </Field>
        {f.extra && (
          <Field label={b.note}>
            <Input value={f.note} onChange={set("note")} maxLength={200} />
          </Field>
        )}
        <Field label={`${b.discount} (Rs.)`}>
          <Input type="number" min={0} step="0.01" value={f.discount} onChange={set("discount")} />
        </Field>
        <Button
          disabled={busy || !f.km}
          onClick={() =>
            void act("complete/", {
              odometer_km: f.km,
              extra_charges_cents: rupeesToCents(f.extra) ?? 0,
              extra_charges_note: f.note,
              discount_cents: rupeesToCents(f.discount) ?? 0,
            })
          }
        >
          {b.complete}
        </Button>
      </div>
    </Card>
  );
}

function PaymentCard({ defaultKind, busy, isAdmin, act }: { defaultKind: string; busy: boolean; isAdmin: boolean; act: Act }) {
  const { t } = useAdmin();
  const b = t.bookings;
  const kinds = Object.entries(b.kinds).filter(([k]) => isAdmin || k !== "refund");
  const [f, setF] = useState({ kind: isAdmin || defaultKind !== "refund" ? defaultKind : "balance", method: "cash", amount: "", note: "" });
  return (
    <Card title={b.recordPayment}>
      <div className="grid grid-cols-2 gap-3">
        <Field label={b.kind}>
          <Select value={f.kind} onChange={(e) => setF({ ...f, kind: e.target.value })} options={kinds as [string, string][]} />
        </Field>
        <Field label={b.method}>
          <Select value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })} options={b.methods} />
        </Field>
        <Field label={b.amount}>
          <Input type="number" min={0} step="0.01" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} />
        </Field>
        <Field label={b.note}>
          <Input value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        </Field>
      </div>
      <Button
        className="mt-3"
        tone="secondary"
        disabled={busy || !f.amount}
        onClick={async () => {
          const ok = await act("record_payment/", { kind: f.kind, method: f.method, amount_cents: rupeesToCents(f.amount), note: f.note });
          if (ok) setF({ ...f, amount: "", note: "" });
        }}
      >
        {b.recordPayment}
      </Button>
    </Card>
  );
}

function NotesCard({ bk, request }: { bk: AdminBooking; request: ReturnType<typeof useAdmin>["request"] }) {
  const { t } = useAdmin();
  const [note, setNote] = useState(bk.internal_note);
  const [saved, setSaved] = useState(false);
  return (
    <Card title={t.bookings.internalNote}>
      <Textarea rows={3} value={note} onChange={(e) => (setNote(e.target.value), setSaved(false))} />
      <div className="mt-2 flex items-center gap-3">
        <Button
          tone="secondary"
          disabled={note === bk.internal_note && !saved}
          onClick={async () => {
            await request(`/bookings/${bk.id}/`, { method: "PATCH", body: { internal_note: note } });
            setSaved(true);
          }}
        >
          {t.ui.save}
        </Button>
        {saved && <span className="text-sm text-green-700">✓</span>}
      </div>
    </Card>
  );
}

function CancelCard({ busy, act }: { busy: boolean; act: Act }) {
  const { t } = useAdmin();
  const [reason, setReason] = useState("");
  return (
    <Card title={t.bookings.cancel}>
      <Field label={t.bookings.cancelReason}>
        <Input value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <Button className="mt-3" tone="danger" disabled={busy} onClick={() => void act("cancel/", { reason })}>
        {t.bookings.cancel}
      </Button>
    </Card>
  );
}
