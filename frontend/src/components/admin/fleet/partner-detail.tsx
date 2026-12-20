"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate, formatLKR, formatMonth } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { BarList } from "../reports/bar-list";
import { thisMonth } from "../reports/payouts";
import { Alert, Badge, Button, Card, Empty, Input, Loading, PageHeader, Table, Td } from "../ui";
import { portionText } from "./partner-portion";
import { PartnerForm } from "./partners";
import type { Agreement, PartnerOwner } from "./types";

type Income = {
  period: { year: number; month: number };
  month: {
    rows: { vehicle_id: number; registration_no: string; name: string; trips: number; days_rented: number; earned_cents: number; owner_share_cents: number; terms: string }[];
    earned_cents: number;
    payable_cents: number;
  };
  history: { year: number; month: number; trips: number; earned_cents: number; owner_share_cents: number }[];
  year_earned_cents: number;
  year_share_cents: number;
};

/** A partner owner: contact and bank details, their vehicles and agreements, and
 * (owners and managers) what the vehicles earned and the partner's share. */
export function PartnerDetail({ id }: { id: string }) {
  const { t, href, isAdmin } = useAdmin();
  const p = t.fleet.partner;
  const owner = useResource<PartnerOwner>(`/fleet/partners/${id}/`);
  const agreements = useResource<Page<Agreement>>(`/fleet/agreements/?owner=${id}&page_size=100`);
  const [editing, setEditing] = useState(false);

  if (owner.error && !owner.data) return <Alert>{t.ui.noResults}</Alert>;
  if (!owner.data) return <Loading />;
  const o = owner.data;

  // One row per vehicle, newest agreement first.
  const byVehicle = new Map<number, Agreement[]>();
  for (const a of agreements.data?.results ?? []) byVehicle.set(a.vehicle, [...(byVehicle.get(a.vehicle) ?? []), a]);
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" });
  const isCurrent = (a: Agreement) => a.start_date <= today && (!a.end_date || a.end_date >= today);
  const terms = (a: Agreement) => portionText(t, a);

  return (
    <>
      <PageHeader
        title={o.name}
        back={
          <Link href={href("/fleet/partners")} className="text-sm text-zinc-500 hover:underline">
            ← {t.admin.nav.partners}
          </Link>
        }
        actions={!editing && <Button tone="secondary" onClick={() => setEditing(true)}>{t.ui.edit}</Button>}
      />
      {editing && (
        <PartnerForm
          owner={o}
          onDone={(saved) => {
            setEditing(false);
            if (saved) owner.reload();
          }}
        />
      )}
      <div className="mb-4 grid gap-4 lg:grid-cols-3">
        <Card title={p.contact}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            {(
              [
                [p.phone, o.phone],
                [p.email, o.email],
                [p.nic, o.nic],
                [p.address, o.address],
                [t.fleet.fields.status, o.is_active ? p.active : t.fleet.choices.status.inactive],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-zinc-500">{k}</dt>
                <dd className="whitespace-pre-line">{v || "-"}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card title={p.bank}>
          <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            {(
              [
                [p.bank_name, o.bank_name],
                [p.bank_branch, o.bank_branch],
                [p.bank_account_name, o.bank_account_name],
                [p.bank_account_no, o.bank_account_no],
              ] as const
            ).map(([k, v]) => (
              <div key={k} className="contents">
                <dt className="text-zinc-500">{k}</dt>
                <dd>{v || "-"}</dd>
              </div>
            ))}
          </dl>
          {o.notes && <p className="mt-3 whitespace-pre-line text-sm text-zinc-600">{o.notes}</p>}
        </Card>
        <Card title={fill(p.vehicleCount, { n: byVehicle.size })}>
          {agreements.loading && !agreements.data ? (
            <Loading />
          ) : byVehicle.size === 0 ? (
            <p className="text-sm text-zinc-500">{p.noVehicles}</p>
          ) : (
            <ul className="divide-y divide-zinc-100 text-sm">
              {[...byVehicle.entries()].map(([vehicleId, list]) => {
                const latest = list[0];
                const current = list.some(isCurrent);
                return (
                  <li key={vehicleId} className="py-2">
                    <span className="flex items-center justify-between gap-2">
                      <Link href={href(`/fleet/vehicles/${vehicleId}`)} className="font-medium hover:underline">
                        {latest.vehicle_registration}
                      </Link>
                      <Badge tone={current ? "green" : "zinc"}>{current ? p.current : p.ended}</Badge>
                    </span>
                    {list.map((a) => (
                      <span key={a.id} className="block text-xs text-zinc-500">
                        {terms(a)} · {formatDate(a.start_date)} – {a.end_date ? formatDate(a.end_date) : p.noEnd}
                      </span>
                    ))}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
      {isAdmin && <PartnerIncome id={id} />}
    </>
  );
}

function PartnerIncome({ id }: { id: string }) {
  const { t, lang, href } = useAdmin();
  const p = t.fleet.partner;
  const rp = t.reports;
  const [month, setMonth] = useState(thisMonth());
  const { data } = useResource<Income>(`/reports/partners/${id}/?month=${month}`);

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-lg font-semibold">{p.income}</h2>
        <Input type="month" className="w-44" value={month} onChange={(e) => e.target.value && setMonth(e.target.value)} aria-label={rp.month} />
      </div>
      {!data ? (
        <Loading />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Tile label={fill(p.earnedIn, { month: formatMonth(data.period.year, data.period.month, lang) })} value={formatLKR(data.month.earned_cents)} />
            <Tile label={fill(p.shareIn, { month: formatMonth(data.period.year, data.period.month, lang) })} value={formatLKR(data.month.payable_cents)} />
            <Tile label={p.earned12} value={formatLKR(data.year_earned_cents)} />
            <Tile label={p.share12} value={formatLKR(data.year_share_cents)} />
          </div>
          <Card title={fill(p.byVehicle, { month: formatMonth(data.period.year, data.period.month, lang) })}>
            {data.month.rows.length === 0 ? (
              <Empty>{p.noIncome}</Empty>
            ) : (
              <Table head={[rp.vehicle, rp.tripsCol, rp.daysRented, rp.earnedCol, p.terms, p.share]}>
                {data.month.rows.map((r) => (
                  <tr key={`${r.vehicle_id}-${r.terms}`}>
                    <Td>
                      <Link href={href(`/fleet/vehicles/${r.vehicle_id}`)} className="font-medium hover:underline">
                        {r.registration_no}
                      </Link>
                      <span className="block text-xs text-zinc-500">{r.name}</span>
                    </Td>
                    <Td className="tabular-nums">{r.trips}</Td>
                    <Td className="tabular-nums">{r.days_rented}</Td>
                    <Td className="tabular-nums">{formatLKR(r.earned_cents)}</Td>
                    <Td>{(r.terms === "fixed" ? rp.fixed : r.terms === "per_hire" ? rp.perHire : r.terms)}</Td>
                    <Td className="font-medium tabular-nums">{formatLKR(r.owner_share_cents)}</Td>
                  </tr>
                ))}
                <tr className="bg-zinc-50 font-semibold">
                  <Td>{rp.total}</Td>
                  <Td />
                  <Td />
                  <Td className="tabular-nums">{formatLKR(data.month.earned_cents)}</Td>
                  <Td />
                  <Td className="tabular-nums">{formatLKR(data.month.payable_cents)}</Td>
                </tr>
              </Table>
            )}
          </Card>
          <Card>
            <BarList
              title={p.history}
              nameLabel={rp.month}
              tableLabel={t.dash.table}
              empty={p.noIncome}
              limit={12}
              columns={[
                { title: rp.tripsCol, format: String },
                { title: rp.earnedCol, format: formatLKR, wide: true },
                { title: p.share, format: formatLKR, wide: true },
              ]}
              rows={[...data.history].reverse().map((h) => ({
                key: `${h.year}-${h.month}`,
                label: formatMonth(h.year, h.month, lang),
                values: [h.trips, h.earned_cents, h.owner_share_cents],
              }))}
            />
            <p className="mt-3 text-xs text-zinc-500">{p.incomeHint}</p>
          </Card>
        </>
      )}
    </section>
  );
}

function Tile({ label, value }: { label: string; value: string }) {
  return (
    <Card>
      <p className="text-sm text-zinc-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
    </Card>
  );
}
