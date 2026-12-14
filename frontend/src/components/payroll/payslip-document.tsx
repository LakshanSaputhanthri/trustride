"use client";

import { useAdmin } from "@/lib/admin/context";
import { formatDate, formatLKR, formatMonth } from "@/lib/format";
import { fill } from "@/lib/i18n";

import type { Payslip } from "./types";

/** The payslip itself, laid out to print on one A4 page ("Save as PDF" in the print dialog). */
export function PayslipDocument({ slip }: { slip: Payslip }) {
  const { t, lang } = useAdmin();
  const p = t.payroll;
  const period = formatMonth(slip.period.year, slip.period.month, lang);
  const earnings: [string, number][] = [];
  if (slip.basic_cents) earnings.push([p.basic, slip.basic_cents]);
  if (slip.no_pay_cents) earnings.push([fill(p.noPay, { days: Number(slip.no_pay_days) }), -slip.no_pay_cents]);
  if (slip.trip_pay_cents || slip.trip_rate_cents)
    earnings.push([fill(p.trips, { n: slip.trips_count, rate: formatLKR(slip.trip_rate_cents) }), slip.trip_pay_cents]);
  if (slip.day_pay_cents || slip.day_rate_cents)
    earnings.push([fill(p.tripDays, { n: slip.trip_days, rate: formatLKR(slip.day_rate_cents) }), slip.day_pay_cents]);
  for (const a of slip.allowances) earnings.push([a.name, a.amount_cents]);
  for (const a of slip.adjustments.filter((x) => x.kind === "earning")) earnings.push([a.name, a.amount_cents]);
  const deductions: [string, number][] = [];
  if (slip.epf_etf) deductions.push([p.epfEmployee, slip.epf_employee_cents]);
  for (const a of slip.adjustments.filter((x) => x.kind === "deduction")) deductions.push([a.name, a.amount_cents]);

  const rows = (items: [string, number][]) =>
    items.map(([label, cents], i) => (
      <tr key={i}>
        <td className="py-1">{label}</td>
        <td className={`py-1 text-right tabular-nums ${cents < 0 ? "text-red-700" : ""}`}>{formatLKR(cents)}</td>
      </tr>
    ));

  return (
    <article className="rounded-xl border border-zinc-200 bg-white p-6 text-sm print:rounded-none print:border-0 print:p-0">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-2 border-b border-zinc-200 pb-4">
        <div>
          <p className="text-lg font-semibold">{slip.company_name}</p>
          {slip.employer_epf_no && (
            <p className="text-xs text-zinc-500">
              {p.employerNo}: {slip.employer_epf_no}
            </p>
          )}
        </div>
        <p className="text-right font-semibold">{fill(p.payslipFor, { period })}</p>
      </header>
      <dl className="mb-4 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
        <dt className="text-zinc-500">{t.payroll.cols.name}</dt>
        <dd className="font-medium">{slip.employee_name}</dd>
        {slip.designation && (
          <>
            <dt className="text-zinc-500">{p.cols.designation}</dt>
            <dd>{slip.designation}</dd>
          </>
        )}
        {slip.epf_no && (
          <>
            <dt className="text-zinc-500">{p.fields.epf_no}</dt>
            <dd>{slip.epf_no}</dd>
          </>
        )}
        {slip.account_no && (
          <>
            <dt className="text-zinc-500">{p.account}</dt>
            <dd>
              {slip.bank_name} {slip.account_no}
            </dd>
          </>
        )}
      </dl>
      <div className="grid gap-6 sm:grid-cols-2 print:grid-cols-2">
        <section>
          <h3 className="mb-1 font-semibold">{p.earnings}</h3>
          <table className="w-full">
            <tbody>
              {rows(earnings)}
              <tr className="border-t border-zinc-200 font-semibold">
                <td className="py-1">{p.totalEarnings}</td>
                <td className="py-1 text-right tabular-nums">{formatLKR(slip.gross_cents)}</td>
              </tr>
            </tbody>
          </table>
        </section>
        <section>
          <h3 className="mb-1 font-semibold">{p.deductions}</h3>
          <table className="w-full">
            <tbody>
              {rows(deductions)}
              <tr className="border-t border-zinc-200 font-semibold">
                <td className="py-1">{p.totalDeductions}</td>
                <td className="py-1 text-right tabular-nums">{formatLKR(slip.deductions_cents)}</td>
              </tr>
            </tbody>
          </table>
        </section>
      </div>
      <div className="mt-6 flex items-center justify-between rounded-lg bg-zinc-100 px-4 py-3 print:bg-transparent print:px-0">
        <span className="font-semibold">{p.net}</span>
        <span className="text-xl font-semibold tabular-nums">{formatLKR(slip.net_cents)}</span>
      </div>
      {slip.epf_etf && (
        <p className="mt-4 text-xs text-zinc-500">
          {p.employerContrib}: {p.epfEmployer} {formatLKR(slip.epf_employer_cents)} · {p.etf} {formatLKR(slip.etf_cents)}
        </p>
      )}
      {slip.paid_at && (
        <p className="mt-2 text-xs text-zinc-500">
          {fill(p.paidOn, { date: formatDate(slip.paid_at, lang) })}
          {slip.paid_method && ` · ${p.method[slip.paid_method as keyof typeof p.method] ?? slip.paid_method}`}
          {slip.paid_ref && ` · ${slip.paid_ref}`}
        </p>
      )}
    </article>
  );
}
