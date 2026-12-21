"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { centsToRupees, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Field, Input, Loading, PageHeader, Textarea } from "../ui";

type Settings = {
  advance_percent: number;
  min_advance_cents: number;
  payment_hold_minutes: number;
  bank_slip_hold_hours: number;
  draft_expiry_minutes: number;
  free_cancellation_days: number;
  min_lead_hours: number;
  bank_transfer_details: string;
};

const NUMBERS = [
  "advance_percent",
  "payment_hold_minutes",
  "bank_slip_hold_hours",
  "draft_expiry_minutes",
  "free_cancellation_days",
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
  } as Record<string, string>);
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
