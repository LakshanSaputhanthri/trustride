"use client";

import Link from "next/link";
import { useState } from "react";

import { STATUS_TONE } from "@/components/site/types";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDateTime, formatLKR, localInputToIso } from "@/lib/format";

import { Alert, Badge, Button, Checkbox, Empty, Input, LinkButton, Loading, PageHeader, Select, Table, Td } from "../ui";
import type { AdminBookingRow } from "./types";

export function BookingList() {
  const { t, href, lang } = useAdmin();
  const b = t.bookings;
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [attention, setAttention] = useState(false);
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ page: String(page) });
  if (search) params.set("search", search);
  if (status) params.set("status", status);
  if (from) params.set("from", localInputToIso(`${from}T00:00`));
  if (to) params.set("to", localInputToIso(`${to}T23:59`));
  if (attention) params.set("needs_attention", "true");
  const { data, error, loading } = useResource<Page<AdminBookingRow>>(`/bookings/?${params}`);
  const reset = <T,>(fn: (v: T) => void) => (v: T) => {
    fn(v);
    setPage(1);
  };

  return (
    <>
      <PageHeader title={b.title} actions={<LinkButton href={href("/bookings/new")}>{b.newBooking}</LinkButton>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input className="max-w-xs" placeholder={t.ui.search} value={search} onChange={(e) => reset(setSearch)(e.target.value)} />
        <Select className="max-w-52" value={status} onChange={(e) => reset(setStatus)(e.target.value)} options={t.booking.statuses} placeholder={t.ui.all} />
        <label className="flex items-center gap-1 text-sm">
          {b.from}
          <Input type="date" className="w-40" value={from} onChange={(e) => reset(setFrom)(e.target.value)} />
        </label>
        <label className="flex items-center gap-1 text-sm">
          {b.to}
          <Input type="date" className="w-40" value={to} onChange={(e) => reset(setTo)(e.target.value)} />
        </label>
        <Checkbox label={b.needsAttention} checked={attention} onChange={(e) => reset(setAttention)(e.target.checked)} />
      </div>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {loading && !data ? (
        <Loading />
      ) : data && data.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        data && (
          <>
            <Table head={[b.cols.ref, b.cols.customer, b.cols.vehicle, b.cols.dates, b.cols.status, b.cols.total, b.cols.paid]}>
              {data.results.map((r) => (
                <tr key={r.id} className={r.needs_attention ? "bg-red-50" : undefined}>
                  <Td>
                    <Link href={href(`/bookings/${r.id}`)} className="font-mono font-medium underline">
                      {r.reference}
                    </Link>
                  </Td>
                  <Td>
                    {r.customer.name || "-"}
                    <span className="block text-xs text-zinc-500">{r.customer.phone}</span>
                  </Td>
                  <Td>
                    {r.vehicle_registration}
                    {r.with_driver && <span className="block text-xs text-zinc-500">{r.driver_name ?? b.noDriver}</span>}
                  </Td>
                  <Td className="whitespace-nowrap text-xs">
                    {formatDateTime(r.start_at, lang)}
                    <br />
                    {formatDateTime(r.end_at, lang)}
                  </Td>
                  <Td>
                    <Badge tone={STATUS_TONE[r.status]}>{t.booking.statuses[r.status as keyof typeof t.booking.statuses]}</Badge>
                    {r.cancel_requested_at ? (
                      <span className="block text-xs font-medium text-red-700">{b.cancelRequested}</span>
                    ) : (
                      r.needs_attention && <span className="block text-xs text-red-700">{b.needsAttention}</span>
                    )}
                  </Td>
                  <Td>{formatLKR(r.grand_total_cents)}</Td>
                  <Td>{formatLKR(r.paid_cents)}</Td>
                </tr>
              ))}
            </Table>
            <div className="mt-4 flex justify-end gap-2">
              <Button tone="secondary" disabled={!data.previous} onClick={() => setPage(page - 1)}>
                ←
              </Button>
              <Button tone="secondary" disabled={!data.next} onClick={() => setPage(page + 1)}>
                →
              </Button>
            </div>
          </>
        )
      )}
    </>
  );
}
