"use client";

import { useAdmin } from "@/lib/admin/context";
import { formatLKR } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Field, Input, Select } from "../ui";

export type PayoutType = "percent" | "fixed_per_hire" | "fixed_monthly";

/** API field that holds the amount for each kind of portion. */
export const PORTION_FIELD: Record<PayoutType, "owner_percent" | "hire_amount_cents" | "monthly_amount_cents"> = {
  percent: "owner_percent",
  fixed_per_hire: "hire_amount_cents",
  fixed_monthly: "monthly_amount_cents",
};

/** The partner's portion: % of each hire, a fixed amount per hire, or a fixed amount per month. */
export function PortionFields({
  payout,
  amount,
  onPayout,
  onAmount,
  error,
  names,
}: {
  payout: PayoutType;
  amount?: string;
  onPayout: (v: PayoutType) => void;
  onAmount?: (v: string) => void;
  error?: string;
  names?: { payout: string; amount: string };
}) {
  const { t } = useAdmin();
  const a = t.fleet.agreement;
  const label = { percent: a.owner_percent, fixed_per_hire: a.hire_amount, fixed_monthly: a.monthly_amount }[payout];
  const controlled = onAmount ? { value: amount ?? "", onChange: (e: React.ChangeEvent<HTMLInputElement>) => onAmount(e.target.value) } : {};
  return (
    <>
      <Field label={a.payout_type}>
        <Select
          name={names?.payout}
          value={payout}
          onChange={(e) => onPayout(e.target.value as PayoutType)}
          options={t.fleet.choices.payout_type}
        />
      </Field>
      <Field label={label} error={error} hint={a.portionHint[payout]}>
        <Input
          key={payout}
          type="number"
          name={names?.amount}
          min={payout === "percent" ? 0.01 : 0}
          max={payout === "percent" ? 100 : undefined}
          step="0.01"
          required
          {...controlled}
        />
      </Field>
    </>
  );
}

/** Short text for an agreement's terms, e.g. "70%", "Rs 5,000 per hire". */
export function portionText(
  t: ReturnType<typeof useAdmin>["t"],
  ag: { payout_type: string; owner_percent: string | null; hire_amount_cents?: number | null; monthly_amount_cents: number | null },
) {
  const p = t.fleet.partner;
  if (ag.payout_type === "percent") return `${Number(ag.owner_percent)}%`;
  if (ag.payout_type === "fixed_per_hire") return fill(p.perHire, { amount: formatLKR(ag.hire_amount_cents) });
  return fill(p.fixedMonthly, { amount: formatLKR(ag.monthly_amount_cents) });
}
