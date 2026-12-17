"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate, formatLKR, formatMonth } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Alert, apiErrors, Badge, Button, Card, Empty, Input, Loading, PageHeader, Table, Td } from "../ui";

type Line = { description: string; quantity: string; unit_cents: number; amount_cents?: number };
type Platform = { business_name: string; address: string; email: string; phone: string; registration_no: string; tax_no: string; payment_instructions: string };
type Summary = {
  subscription: {
    mode: "plan" | "manual" | "free";
    plan: string | null;
    trial_ends_on: string | null;
    monthly_fee_cents: number;
    included_vehicles: number;
    per_vehicle_cents: number;
    commission_percent: string;
  } | null;
  vehicles: number;
  suspended: boolean;
  estimate: { lines: Line[]; subtotal_cents: number };
  unpaid_count: number;
  unpaid_cents: number;
  platform: Platform;
};
type Invoice = {
  id: number;
  number: string;
  year: number | null;
  month: number | null;
  status: "issued" | "paid" | "void" | "draft";
  issue_date: string;
  due_date: string;
  subtotal_cents: number;
  tax_label: string;
  tax_percent: string;
  tax_cents: number;
  total_cents: number;
  notes: string;
  paid_at: string | null;
  lines: Line[];
  has_slip: boolean;
  slip_uploaded_at: string | null;
  company_name: string;
  company_address: string;
  overdue: boolean;
};

const STATUS_TONE = { issued: "amber", paid: "green", void: "zinc", draft: "zinc" } as const;

export function BillingPage() {
  const { t, href, lang } = useAdmin();
  const bl = t.billing;
  const summary = useResource<Summary>("/billing/summary/");
  const invoices = useResource<Invoice[]>("/billing/invoices/");
  if (summary.error && !summary.data) return <Alert>{t.auth.genericError}</Alert>;
  if (!summary.data) return <Loading />;
  const s = summary.data;
  const sub = s.subscription;
  const pct = sub ? Number(sub.commission_percent) : 0;

  return (
    <>
      <PageHeader title={bl.title} actions={s.unpaid_count ? <Badge tone="amber">{fill(bl.unpaidTotal, { amount: formatLKR(s.unpaid_cents) })}</Badge> : null} />
      {s.suspended && (
        <div role="alert" className="mb-4 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          <p className="font-semibold">{bl.suspendedTitle}</p>
          <p className="mt-1">{s.unpaid_count ? bl.suspendedPay : bl.suspendedContact}</p>
        </div>
      )}
      <div className="mb-4 grid gap-4 md:grid-cols-2">
        <Card title={bl.plan}>
          {!sub ? (
            <p className="text-sm text-zinc-500">{bl.noPlan}</p>
          ) : (
            <div className="flex flex-col gap-1 text-sm">
              <p className="text-lg font-semibold">{sub.plan ?? bl.modes[sub.mode]}</p>
              {sub.mode !== "plan" && sub.plan && <p className="text-zinc-500">{bl.modes[sub.mode]}</p>}
              {sub.trial_ends_on && new Date(sub.trial_ends_on) >= new Date(new Date().toDateString()) && (
                <p className="text-green-700">{fill(bl.trialUntil, { date: formatDate(sub.trial_ends_on, lang) })}</p>
              )}
              {sub.mode === "plan" && (
                <ul className="mt-1 list-inside list-disc text-zinc-700">
                  {sub.monthly_fee_cents > 0 && (
                    <li>
                      {bl.monthlyFee}: {formatLKR(sub.monthly_fee_cents)}
                      {sub.included_vehicles > 0 && ` (${fill(bl.included, { n: sub.included_vehicles })})`}
                    </li>
                  )}
                  {sub.per_vehicle_cents > 0 && <li>{fill(bl.perVehicle, { amount: formatLKR(sub.per_vehicle_cents) })}</li>}
                  {pct > 0 && <li>{fill(bl.commission, { pct })}</li>}
                </ul>
              )}
              <p className="mt-1 text-zinc-500">{fill(bl.vehicles, { n: s.vehicles })}</p>
            </div>
          )}
        </Card>
        {sub?.mode === "plan" && (
          <Card title={bl.thisMonth}>
            {s.estimate.lines.length === 0 ? (
              <p className="text-sm text-zinc-500">{bl.nothingYet}</p>
            ) : (
              <ul className="flex flex-col gap-1 text-sm">
                {s.estimate.lines.map((l, i) => (
                  <li key={i} className="flex justify-between gap-3">
                    <span>
                      {l.description}
                      {Number(l.quantity) !== 1 && ` × ${Number(l.quantity)}`}
                    </span>
                    <span className="tabular-nums">{formatLKR(Math.round(Number(l.quantity) * l.unit_cents))}</span>
                  </li>
                ))}
                <li className="mt-1 flex justify-between border-t border-zinc-200 pt-1 font-semibold">
                  <span>{bl.subtotal}</span>
                  <span className="tabular-nums">{formatLKR(s.estimate.subtotal_cents)}</span>
                </li>
              </ul>
            )}
          </Card>
        )}
      </div>
      <h2 className="mb-2 font-semibold">{bl.invoices}</h2>
      {!invoices.data ? (
        <Loading />
      ) : invoices.data.length === 0 ? (
        <Empty>{bl.noInvoices}</Empty>
      ) : (
        <Table head={[bl.number, bl.period, bl.issued, bl.due, bl.amount, ""]}>
          {invoices.data.map((inv) => (
            <tr key={inv.id}>
              <Td>
                <Link href={href(`/billing/${inv.id}`)} className="font-mono font-medium underline">
                  {inv.number}
                </Link>
              </Td>
              <Td>{inv.year && inv.month ? formatMonth(inv.year, inv.month, lang) : "-"}</Td>
              <Td>{formatDate(inv.issue_date, lang)}</Td>
              <Td>{formatDate(inv.due_date, lang)}</Td>
              <Td className="tabular-nums">{formatLKR(inv.total_cents)}</Td>
              <Td>
                <Badge tone={inv.overdue ? "red" : STATUS_TONE[inv.status]}>{inv.overdue ? bl.overdue : bl.status[inv.status]}</Badge>
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}

export function InvoicePage({ id }: { id: string }) {
  const { t, href, lang, request } = useAdmin();
  const bl = t.billing;
  const { data, error, reload } = useResource<Invoice>(`/billing/invoices/${id}/`);
  const summary = useResource<Summary>("/billing/summary/");
  const [problem, setProblem] = useState<string | null>(null);
  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  const inv = data;
  const p = summary.data?.platform;

  async function upload(file: File) {
    setProblem(null);
    const fd = new FormData();
    fd.set("slip", file);
    try {
      await request(`/billing/invoices/${inv.id}/upload_slip/`, { method: "POST", body: fd });
      reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(r.fields)[0] ?? r.general);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between print:hidden">
        <Link href={href("/billing")} className="text-sm text-zinc-500">
          ← {bl.back}
        </Link>
        <Button tone="secondary" onClick={() => window.print()}>
          {bl.print}
        </Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-[3fr_1fr] print:block">
        <article className="rounded-xl border border-zinc-200 bg-white p-6 text-sm print:border-0 print:p-0">
          <header className="mb-6 flex flex-wrap justify-between gap-4">
            <div>
              <p className="text-lg font-semibold">{p?.business_name}</p>
              {p?.address && <p className="whitespace-pre-line text-zinc-500">{p.address}</p>}
              <p className="text-zinc-500">{[p?.phone, p?.email].filter(Boolean).join(" · ")}</p>
              {p?.tax_no && inv.tax_label && (
                <p className="text-zinc-500">
                  {inv.tax_label} {p.tax_no}
                </p>
              )}
            </div>
            <div className="text-right">
              <p className="text-lg font-semibold">{fill(bl.invoice, { number: inv.number })}</p>
              <p>
                {bl.issued}: {formatDate(inv.issue_date, lang)}
              </p>
              <p>
                {bl.due}: {formatDate(inv.due_date, lang)}
              </p>
              <span className="mt-1 inline-block">
                <Badge tone={inv.overdue ? "red" : STATUS_TONE[inv.status]}>{inv.overdue ? bl.overdue : bl.status[inv.status]}</Badge>
              </span>
            </div>
          </header>
          <p className="text-xs uppercase tracking-wide text-zinc-500">{bl.billTo}</p>
          <p className="mb-6 font-medium">
            {inv.company_name}
            {inv.company_address && <span className="block whitespace-pre-line font-normal text-zinc-500">{inv.company_address}</span>}
          </p>
          <table className="w-full">
            <thead className="border-b border-zinc-200 text-left text-xs text-zinc-500">
              <tr>
                <th className="py-2 font-medium">{bl.description}</th>
                <th className="py-2 text-right font-medium">{bl.qty}</th>
                <th className="py-2 text-right font-medium">{bl.unit}</th>
                <th className="py-2 text-right font-medium">{bl.amount}</th>
              </tr>
            </thead>
            <tbody className="tabular-nums">
              {inv.lines.map((l, i) => (
                <tr key={i} className="border-b border-zinc-100">
                  <td className="py-2">{l.description}</td>
                  <td className="py-2 text-right">{Number(l.quantity)}</td>
                  <td className="py-2 text-right">{formatLKR(l.unit_cents)}</td>
                  <td className="py-2 text-right">{formatLKR(l.amount_cents ?? 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <dl className="ml-auto mt-4 grid max-w-xs grid-cols-2 gap-y-1 tabular-nums">
            <dt>{bl.subtotal}</dt>
            <dd className="text-right">{formatLKR(inv.subtotal_cents)}</dd>
            {inv.tax_label && (
              <>
                <dt>
                  {inv.tax_label} {Number(inv.tax_percent)}%
                </dt>
                <dd className="text-right">{formatLKR(inv.tax_cents)}</dd>
              </>
            )}
            <dt className="border-t border-zinc-200 pt-1 font-semibold">{bl.totalDue}</dt>
            <dd className="border-t border-zinc-200 pt-1 text-right font-semibold">{formatLKR(inv.total_cents)}</dd>
          </dl>
          {inv.notes && <p className="mt-4 whitespace-pre-line text-zinc-600">{inv.notes}</p>}
          {p?.payment_instructions && inv.status === "issued" && (
            <div className="mt-6 rounded-lg bg-zinc-50 p-3">
              <p className="font-medium">{bl.howToPay}</p>
              <p className="whitespace-pre-line text-zinc-700">{p.payment_instructions}</p>
            </div>
          )}
          {inv.paid_at && <p className="mt-4 text-green-700">{fill(bl.paidOn, { date: formatDate(inv.paid_at, lang) })}</p>}
        </article>
        {inv.status === "issued" && (
          <Card title={bl.uploadSlip} className="h-fit print:hidden">
            {problem && <Alert>{problem}</Alert>}
            {inv.has_slip && inv.slip_uploaded_at && (
              <p className="mb-2 text-sm text-green-700">{fill(bl.slipUploaded, { date: formatDate(inv.slip_uploaded_at, lang) })}</p>
            )}
            <Input
              type="file"
              accept="image/jpeg,image/png,image/webp,application/pdf"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) void upload(f);
                e.target.value = "";
              }}
            />
          </Card>
        )}
      </div>
    </div>
  );
}
