"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate, formatLKR, formatMonth } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Alert, Badge, Button, Card, Empty, Input, Loading, PageHeader, Table, Td } from "../ui";

type Payouts = {
  period: { year: number; month: number };
  salaries: {
    source: "estimate" | "draft" | "finalized";
    run_id: number | null;
    items: {
      user_id: number;
      name: string;
      designation: string;
      role: string;
      trips: number;
      gross_cents: number;
      net_cents: number;
      employer_cents: number;
      paid_at: string | null;
      bank_name: string;
      account_no: string;
    }[];
    net_cents: number;
    employer_cents: number;
    paid_cents: number;
  };
  partners: {
    owners: { owner_id: number; name: string; phone?: string; bank_name?: string; bank_account_no?: string; payable_cents: number; vehicles: { registration_no: string }[] }[];
    total_cents: number;
  };
  total_cents: number;
};

export const thisMonth = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" }).slice(0, 7);

/** What the company pays out for a month: salaries (drivers first) and partner shares. */
export function PayoutsPage() {
  const { t, lang, href, openFile } = useAdmin();
  const p = t.payouts;
  const [month, setMonth] = useState(thisMonth());
  const { data, error } = useResource<Payouts>(`/reports/payouts/?month=${month}`);

  const header = (
    <PageHeader
      title={p.title}
      actions={<Input type="month" className="w-44" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label={t.reports.month} />}
    />
  );
  if (!data) {
    return (
      <>
        {header}
        {error ? <Alert>{t.auth.genericError}</Alert> : <Loading />}
      </>
    );
  }

  const s = data.salaries;
  const drivers = s.items.filter((i) => i.role === "driver");
  const sourceNote = { estimate: p.estimate, draft: p.draft, finalized: p.finalized }[s.source];

  return (
    <>
      {header}
      <p className="-mt-2 mb-4 text-sm text-zinc-500">{fill(p.intro, { month: formatMonth(data.period.year, data.period.month, lang) })}</p>
      <div className="mb-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label={p.salaries} value={formatLKR(s.net_cents)} sub={fill(p.people, { n: s.items.length, drivers: drivers.length })} />
        <Tile label={p.employer} value={formatLKR(s.employer_cents)} sub={p.employerHint} />
        <Tile label={p.partners} value={formatLKR(data.partners.total_cents)} sub={fill(p.owners, { n: data.partners.owners.length })} />
        <Tile label={p.total} value={formatLKR(data.total_cents)} strong />
      </div>

      <Card
        title={p.salaries}
        className="mb-4"
        actions={
          <span className="flex items-center gap-2">
            <Badge tone={s.source === "finalized" ? "green" : s.source === "draft" ? "amber" : "zinc"}>{sourceNote}</Badge>
            <Link href={href(s.run_id ? `/payroll/runs/${s.run_id}` : "/payroll")} className="text-sm underline">
              {p.openPayroll}
            </Link>
          </span>
        }
      >
        {s.source === "estimate" && <p className="mb-3 text-sm text-zinc-500">{p.estimateHint}</p>}
        {s.items.length === 0 ? (
          <Empty>{p.noStaff}</Empty>
        ) : (
          <Table head={[p.person, p.trips, p.gross, p.net, p.status]}>
            {s.items.map((i) => (
              <tr key={i.user_id}>
                <Td>
                  <span className="font-medium">{i.name}</span>
                  <span className="block text-xs text-zinc-500">
                    {[i.role === "driver" ? p.driver : i.designation || p.staff, i.bank_name, i.account_no].filter(Boolean).join(" · ")}
                  </span>
                </Td>
                <Td className="tabular-nums">{i.trips || "-"}</Td>
                <Td className="tabular-nums">{formatLKR(i.gross_cents)}</Td>
                <Td className="font-medium tabular-nums">{formatLKR(i.net_cents)}</Td>
                <Td>{i.paid_at ? <Badge tone="green">{fill(p.paidOn, { date: formatDate(i.paid_at, lang) })}</Badge> : <Badge>{p.unpaid}</Badge>}</Td>
              </tr>
            ))}
          </Table>
        )}
      </Card>

      <Card
        title={p.partners}
        actions={
          data.partners.owners.length > 0 && (
            <Button tone="secondary" onClick={() => openFile(`/reports/partners/?month=${month}&download=csv`)}>
              {t.reports.download}
            </Button>
          )
        }
      >
        {data.partners.owners.length === 0 ? (
          <Empty>{t.reports.noPartners}</Empty>
        ) : (
          <Table head={[p.owner, p.bank, p.vehicles, p.payable]}>
            {data.partners.owners.map((o) => (
              <tr key={o.owner_id}>
                <Td>
                  <span className="font-medium">{o.name}</span>
                  {o.phone && <span className="block text-xs text-zinc-500">{o.phone}</span>}
                </Td>
                <Td>{[o.bank_name, o.bank_account_no].filter(Boolean).join(" · ") || "-"}</Td>
                <Td>{o.vehicles.map((v) => v.registration_no).join(", ")}</Td>
                <Td className="font-medium tabular-nums">{formatLKR(o.payable_cents)}</Td>
              </tr>
            ))}
          </Table>
        )}
        <p className="mt-3 text-xs text-zinc-500">
          {p.partnersHint}{" "}
          <Link href={href("/reports")} className="underline">
            {t.reports.title}
          </Link>
        </p>
      </Card>
    </>
  );
}

function Tile({ label, value, sub, strong }: { label: string; value: string; sub?: string; strong?: boolean }) {
  return (
    <Card className={strong ? "ring-1 ring-zinc-900/10" : undefined}>
      <p className="text-sm text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      {sub && <p className="mt-1 text-xs text-zinc-500">{sub}</p>}
    </Card>
  );
}
