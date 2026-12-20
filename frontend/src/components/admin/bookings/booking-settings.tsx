"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { centsToRupees, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, Loading, PageHeader, Textarea } from "../ui";

type Settings = {
  advance_percent: number;
  min_advance_cents: number;
  payment_hold_minutes: number;
  bank_slip_hold_hours: number;
  draft_expiry_minutes: number;
  free_cancellation_hours: number;
  min_lead_hours: number;
  bank_transfer_details: string;
  payhere_enabled: boolean;
  payhere_sandbox: boolean;
  payhere_merchant_id: string;
  payhere_secret_set: boolean;
  payhere_notify_url: string;
};

const NUMBERS = [
  "advance_percent",
  "payment_hold_minutes",
  "bank_slip_hold_hours",
  "draft_expiry_minutes",
  "free_cancellation_hours",
  "min_lead_hours",
] as const;

export function BookingSettingsPage() {
  const { t, isAdmin } = useAdmin();
  const { data } = useResource<Settings>("/booking-settings/");
  if (!data) return <Loading />;
  return (
    <>
      <PageHeader title={t.bookings.settingsTitle} />
      <SettingsForm key={JSON.stringify(data)} initial={data} readOnly={!isAdmin} />
    </>
  );
}

function SettingsForm({ initial, readOnly }: { initial: Settings; readOnly: boolean }) {
  const { t, request } = useAdmin();
  const s = t.bookings.settings;
  const [f, setF] = useState({
    ...Object.fromEntries(NUMBERS.map((k) => [k, String(initial[k])])),
    min_advance: centsToRupees(initial.min_advance_cents),
    bank_transfer_details: initial.bank_transfer_details,
    payhere_enabled: initial.payhere_enabled,
    payhere_sandbox: initial.payhere_sandbox,
    payhere_merchant_id: initial.payhere_merchant_id,
    payhere_merchant_secret: "",
  } as Record<string, string | boolean>);
  const [errors, setErrors] = useState<{ fields: Record<string, string>; general: string | null } | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const text = (k: string) => ({
    value: f[k] as string,
    disabled: readOnly,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => (setF({ ...f, [k]: e.target.value }), setSaved(false)),
  });
  const err = errors?.fields ?? {};

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors(null);
    try {
      const { min_advance, ...rest } = f;
      await request("/booking-settings/", {
        method: "PATCH",
        body: { ...rest, min_advance_cents: rupeesToCents(min_advance as string) ?? 0 },
      });
      setSaved(true);
    } catch (error) {
      setErrors(apiErrors(error, t.auth.genericError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex max-w-2xl flex-col gap-4">
      {errors?.general && <Alert>{errors.general}</Alert>}
      {saved && <Alert tone="green">{s.saved}</Alert>}
      <Card title={s.payments}>
        <div className="grid gap-3 sm:grid-cols-2">
          {NUMBERS.map((k) => (
            <Field key={k} label={s[k]} error={err[k]}>
              <Input type="number" min={0} {...text(k)} />
            </Field>
          ))}
          <Field label={s.min_advance} error={err.min_advance_cents}>
            <Input type="number" min={0} step="0.01" {...text("min_advance")} />
          </Field>
        </div>
      </Card>
      <Card title={s.bank}>
        <Field label={s.bank_transfer_details} error={err.bank_transfer_details}>
          <Textarea rows={4} {...text("bank_transfer_details")} />
        </Field>
      </Card>
      <Card title={s.payhere}>
        <div className="flex flex-col gap-3">
          <Checkbox label={s.payhere_enabled} disabled={readOnly} checked={f.payhere_enabled as boolean} onChange={(e) => setF({ ...f, payhere_enabled: e.target.checked })} />
          <Checkbox label={s.payhere_sandbox} disabled={readOnly} checked={f.payhere_sandbox as boolean} onChange={(e) => setF({ ...f, payhere_sandbox: e.target.checked })} />
          <Field label={s.payhere_merchant_id} error={err.payhere_merchant_id}>
            <Input {...text("payhere_merchant_id")} />
          </Field>
          <Field label={s.payhere_merchant_secret} hint={initial.payhere_secret_set ? s.secretSet : undefined} error={err.payhere_merchant_secret}>
            <Input type="password" autoComplete="off" {...text("payhere_merchant_secret")} />
          </Field>
          <Field label={s.notifyUrl}>
            <Input readOnly value={initial.payhere_notify_url} onFocus={(e) => e.target.select()} />
          </Field>
          {err.payhere_enabled && <Alert>{err.payhere_enabled}</Alert>}
        </div>
      </Card>
      {!readOnly && (
        <div>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </div>
      )}
    </form>
  );
}
