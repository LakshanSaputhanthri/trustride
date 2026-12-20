"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate, formatLKR } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Alert, Badge, Button, Card, Empty, Input, Loading, PageHeader, Table, Td } from "../ui";
import { EarnedChart, type SeriesPoint } from "./earned-chart";

type Overview = {
  period: { year: number; month: number };
  earned_cents: number;
  trips_completed: number;
  rental_days: number;
  bookings_made: number;
  bookings_cancelled: number;
  website_share: number | null;
  cash: { received_cents: number; refunds_cents: number; net_cents: number; deposits_in_cents: number; deposits_out_cents: number };
  outstanding: { count: number; total_cents: number; items: { id: number; reference: string; due_cents: number; completed_at: string; customer: string }[] };
  rating: { average: number | null; count: number };
  series: SeriesPoint[];
};
type VehicleRow = {
  vehicle_id: number;
  registration_no: string;
  name: string;
  ownership: string;
  trips: number;
  earned_cents: number;
  days_rented: number;
  utilisation: number;
  owner: { id: number; name: string } | null;
  owner_share_cents: number;
  company_share_cents: number;
  terms?: string;
  shares: { owner: { id: number; name: string }; terms: string; share_cents: number }[];
};
type Vehicles = { rows: VehicleRow[]; totals: { earned_cents: number; owner_share_cents: number; company_share_cents: number; trips: number } };
type Partners = {
  owners: {
    owner_id: number;
    name: string;
    phone?: string;
    bank_name?: string;
    bank_account_no?: string;
    payable_cents: number;
    vehicles: { registration_no: string; name: string; trips: number; days_rented: number; earned_cents: number; owner_share_cents: number; terms: string }[];
  }[];
  total_cents: number;
};

const thisMonth = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" }).slice(0, 7);

export function ReportsPage() {
  const { t } = useAdmin();
  const rp = t.reports;
  const [month, setMonth] = useState(thisMonth());
  const [tab, setTab] = useState<"overview" | "vehicles" | "partners">("overview");
  return (
    <>
      <PageHeader title={rp.title} actions={<Input type="month" className="w-44" max={thisMonth()} value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label={rp.month} />} />
      <div className="mb-4 flex gap-1 border-b border-zinc-200 text-sm">
        {(["overview", "vehicles", "partners"] as const).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`-mb-px border-b-2 px-3 py-2 ${tab === k ? "border-zinc-900 font-medium" : "border-transparent text-zinc-500"}`}
          >
            {rp.tabs[k]}
          </button>
        ))}
      </div>
      {tab === "overview" && <OverviewTab month={month} />}
      {tab === "vehicles" && <VehiclesTab month={month} />}
      {tab === "partners" && <PartnersTab month={month} />}
    </>
  );
}

function Tile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <Card>
      <p className="text-sm text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {sub && <p className="mt-1 text-xs text-zinc-500">{sub}</p>}
    </Card>
  );
}

function OverviewTab({ month }: { month: string }) {
  const { t, href, lang } = useAdmin();
  const rp = t.reports;
  const { data, error } = useResource<Overview>(`/reports/overview/?month=${month}`);
  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  return (
    <div className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Tile label={rp.earned} value={formatLKR(data.earned_cents)} sub={fill(rp.trips, { n: data.trips_completed, days: data.rental_days })} />
        <Tile
          label={rp.cashIn}
          value={formatLKR(data.cash.net_cents)}
          sub={data.cash.refunds_cents ? fill(rp.refunds, { amount: formatLKR(data.cash.refunds_cents) }) : undefined}
        />
        <Tile
          label={rp.bookings}
          value={String(data.bookings_made)}
          sub={[
            data.bookings_cancelled ? fill(rp.cancelled, { n: data.bookings_cancelled }) : "",
            data.website_share !== null ? fill(rp.website, { pct: data.website_share }) : "",
          ]
            .filter(Boolean)
            .join(" · ")}
        />
        <Tile
          label={rp.rating}
          value={data.rating.average ? `${data.rating.average.toFixed(1)} ★` : "-"}
          sub={data.rating.count ? fill(t.reviews.count, { n: data.rating.count }) : rp.noRating}
        />
      </div>
      <Card>
        <EarnedChart series={data.series} selected={data.period} />
        <p className="mt-3 text-xs text-zinc-500">
          {fill(rp.deposits, { in: formatLKR(data.cash.deposits_in_cents), out: formatLKR(data.cash.deposits_out_cents) })}
        </p>
      </Card>
      <Card title={`${rp.unpaidList} · ${formatLKR(data.outstanding.total_cents)}`}>
        {data.outstanding.count === 0 ? (
          <p className="text-sm text-zinc-500">{rp.noneUnpaid}</p>
        ) : (
          <>
            <p className="mb-2 text-sm text-zinc-500">{fill(rp.outstandingHint, { n: data.outstanding.count })}</p>
            <ul className="divide-y divide-zinc-100 text-sm">
              {data.outstanding.items.map((o) => (
                <li key={o.reference} className="flex justify-between py-2">
                  <span>
                    <Link href={href(`/bookings/${o.id}`)} className="font-mono font-medium underline">
                      {o.reference}
                    </Link>{" "}
                    · {o.customer} · {formatDate(o.completed_at, lang)}
                  </span>
                  <span className="font-medium tabular-nums">{formatLKR(o.due_cents)}</span>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>
    </div>
  );
}

function VehiclesTab({ month }: { month: string }) {
  const { t } = useAdmin();
  const rp = t.reports;
  const { data } = useResource<Vehicles>(`/reports/vehicles/?month=${month}`);
  if (!data) return <Loading />;
  if (data.rows.length === 0) return <Empty>{t.ui.noResults}</Empty>;
  return (
    <>
      <p className="mb-3 text-sm text-zinc-500">{rp.ownedHint}</p>
      <Table head={[rp.vehicle, rp.tripsCol, rp.daysRented, rp.utilisation, rp.earnedCol, rp.ownerShare, rp.companyShare]}>
        {data.rows.map((r) => (
          <tr key={r.vehicle_id}>
            <Td>
              <span className="font-medium">{r.registration_no}</span>
              <span className="block text-xs text-zinc-500">
                {r.name}
                {r.shares.map((sh) => ` · ${sh.owner.name} (${(sh.terms === "fixed" ? rp.fixed : sh.terms === "per_hire" ? rp.perHire : sh.terms)})`).join("")}
              </span>
            </Td>
            <Td className="tabular-nums">{r.trips}</Td>
            <Td className="tabular-nums">{r.days_rented}</Td>
            <Td>
              <span className="flex items-center gap-2">
                <span className="h-1.5 w-16 overflow-hidden rounded-full bg-zinc-100">
                  <span className="block h-full rounded-full" style={{ width: `${Math.min(100, r.utilisation)}%`, background: "#257de0" }} />
                </span>
                <span className="tabular-nums">{r.utilisation}%</span>
              </span>
            </Td>
            <Td className="tabular-nums">{formatLKR(r.earned_cents)}</Td>
            <Td className="tabular-nums">{r.owner ? formatLKR(r.owner_share_cents) : "-"}</Td>
            <Td className="font-medium tabular-nums">{formatLKR(r.company_share_cents)}</Td>
          </tr>
        ))}
        <tr className="bg-zinc-50 font-semibold">
          <Td>{rp.total}</Td>
          <Td className="tabular-nums">{data.totals.trips}</Td>
          <Td />
          <Td />
          <Td className="tabular-nums">{formatLKR(data.totals.earned_cents)}</Td>
          <Td className="tabular-nums">{formatLKR(data.totals.owner_share_cents)}</Td>
          <Td className="tabular-nums">{formatLKR(data.totals.company_share_cents)}</Td>
        </tr>
      </Table>
    </>
  );
}

function PartnersTab({ month }: { month: string }) {
  const { t, openFile } = useAdmin();
  const rp = t.reports;
  const { data } = useResource<Partners>(`/reports/partners/?month=${month}`);
  if (!data) return <Loading />;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <p className="text-sm">
          {rp.payable}: <span className="font-semibold">{formatLKR(data.total_cents)}</span>
        </p>
        <Button tone="secondary" onClick={() => openFile(`/reports/partners/?month=${month}&download=csv`)}>
          {rp.download}
        </Button>
      </div>
      {data.owners.length === 0 ? (
        <Empty>{rp.noPartners}</Empty>
      ) : (
        data.owners.map((o) => (
          <Card
            key={o.owner_id}
            title={o.name}
            actions={<Badge tone="blue">{`${rp.payable} ${formatLKR(o.payable_cents)}`}</Badge>}
          >
            {(o.bank_name || o.bank_account_no) && (
              <p className="mb-2 text-sm text-zinc-500">
                {o.bank_name} {o.bank_account_no} {o.phone && `· ${o.phone}`}
              </p>
            )}
            <ul className="divide-y divide-zinc-100 text-sm">
              {o.vehicles.map((v) => (
                <li key={v.registration_no} className="flex flex-wrap justify-between gap-2 py-2">
                  <span>
                    <span className="font-medium">{v.registration_no}</span> · {v.name} · {fill(rp.trips, { n: v.trips, days: v.days_rented })}
                  </span>
                  <span className="tabular-nums">
                    {formatLKR(v.earned_cents)} × {(v.terms === "fixed" ? rp.fixed : v.terms === "per_hire" ? rp.perHire : v.terms)} ={" "}
                    <span className="font-semibold">{formatLKR(v.owner_share_cents)}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ))
      )}
    </div>
  );
}
