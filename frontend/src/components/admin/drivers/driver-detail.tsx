"use client";

import Link from "next/link";
import { useState } from "react";

import { STATUS_TONE } from "@/components/site/types";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";
import { fill } from "@/lib/i18n";

import type { DriverTrip } from "../../driver/types";
import { Alert, apiErrors, Badge, Button, Card, Empty, Field, Input, Loading, PageHeader } from "../ui";
import { DriverForm } from "./driver-form";
import { LicenceBadge } from "./driver-list";
import type { Driver, Leave } from "./types";

const ROOT_DOMAIN = process.env.NEXT_PUBLIC_ROOT_DOMAIN ?? "localhost:3000";

export function DriverDetail({ id }: { id: string }) {
  const { t, href } = useAdmin();
  const dr = t.drivers;
  const { data, error, reload } = useResource<Driver>(`/drivers/${id}/`);
  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  const portal = `${typeof window === "undefined" ? "http:" : window.location.protocol}//driver.${ROOT_DOMAIN}`;

  return (
    <>
      <PageHeader
        back={<Link href={href("/drivers")}>← {dr.title}</Link>}
        title={data.full_name || data.phone}
        actions={<LicenceBadge d={data} />}
      />
      <p className="-mt-2 mb-4 text-sm text-zinc-500">{fill(dr.portalLink, { url: portal })}</p>
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr]">
        <div className="flex flex-col gap-4">
          <DriverForm key={JSON.stringify(data)} driver={data} onSaved={reload} />
          <LicenceFile driver={data} onChange={reload} />
        </div>
        <div className="flex flex-col gap-4">
          <TripsCard driverId={data.id} />
          <LeaveCard driver={data} />
        </div>
      </div>
    </>
  );
}

function LicenceFile({ driver, onChange }: { driver: Driver; onChange: () => void }) {
  const { t, request, openFile, isAdmin } = useAdmin();
  const [error, setError] = useState<string | null>(null);
  async function upload(file: File) {
    setError(null);
    const fd = new FormData();
    fd.set("licence_file", file);
    try {
      await request(`/drivers/${driver.id}/`, { method: "PATCH", body: fd });
      onChange();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    }
  }
  return (
    <Card title={t.drivers.fields.licence_file}>
      {error && <Alert>{error}</Alert>}
      <div className="flex flex-wrap items-center gap-3">
        {driver.licence_url && (
          <Button tone="secondary" onClick={() => openFile(driver.licence_url!)}>
            {t.drivers.viewLicence}
          </Button>
        )}
        {isAdmin && (
          <Input
            type="file"
            accept="image/jpeg,image/png,image/webp,application/pdf"
            className="max-w-xs"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) void upload(file);
              e.target.value = "";
            }}
          />
        )}
      </div>
    </Card>
  );
}

function TripsCard({ driverId }: { driverId: number }) {
  const { t, lang } = useAdmin();
  const dr = t.drivers;
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const { data } = useResource<Page<DriverTrip & { status: string }>>(`/drivers/${driverId}/trips/?scope=${scope}&page_size=20`);
  return (
    <Card
      title={dr.trips}
      actions={
        <div className="flex gap-1 text-sm">
          {(["upcoming", "past"] as const).map((s) => (
            <button key={s} type="button" onClick={() => setScope(s)} className={`rounded px-2 py-1 ${scope === s ? "bg-zinc-900 text-white" : "text-zinc-600"}`}>
              {dr[s]}
            </button>
          ))}
        </div>
      }
    >
      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty>{dr.noTrips}</Empty>
      ) : (
        <ul className="divide-y divide-zinc-100 text-sm">
          {data.results.map((trip) => (
            <li key={trip.reference} className="flex items-center justify-between gap-2 py-2">
              <span>
                <span className="font-mono font-medium">{trip.reference}</span> · {trip.vehicle.registration_no}
                <span className="block text-xs text-zinc-500">{formatDateTime(trip.start_at, lang)}</span>
              </span>
              <Badge tone={STATUS_TONE[trip.status]}>{t.booking.statuses[trip.status as keyof typeof t.booking.statuses]}</Badge>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function LeaveCard({ driver }: { driver: Driver }) {
  const { t, request, lang } = useAdmin();
  const dr = t.drivers;
  const { data, reload } = useResource<Page<Leave>>(`/driver-leaves/?driver=${driver.user_id}&current=1`);
  const [f, setF] = useState({ start_date: "", end_date: "", reason: "" });
  const [error, setError] = useState<string | null>(null);

  async function add() {
    setError(null);
    try {
      await request("/driver-leaves/", { body: { driver: driver.user_id, ...f, end_date: f.end_date || f.start_date } });
      setF({ start_date: "", end_date: "", reason: "" });
      reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    }
  }

  async function remove(id: number) {
    await request(`/driver-leaves/${id}/`, { method: "DELETE" });
    reload();
  }

  return (
    <Card title={dr.leave}>
      {error && <Alert>{error}</Alert>}
      {data && data.results.length === 0 && <p className="mb-3 text-sm text-zinc-500">{dr.noLeave}</p>}
      <ul className="mb-3 divide-y divide-zinc-100 text-sm">
        {data?.results.map((l) => (
          <li key={l.id} className="flex items-center justify-between py-2">
            <span>
              {formatDate(l.start_date, lang)}
              {l.end_date !== l.start_date && ` – ${formatDate(l.end_date, lang)}`}
              {l.reason && <span className="block text-xs text-zinc-500">{l.reason}</span>}
            </span>
            <Button tone="ghost" onClick={() => void remove(l.id)}>
              {t.ui.delete}
            </Button>
          </li>
        ))}
      </ul>
      <div className="grid grid-cols-2 gap-2">
        <Field label={t.driver.from}>
          <Input type="date" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} />
        </Field>
        <Field label={t.driver.to}>
          <Input type="date" min={f.start_date} value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} />
        </Field>
      </div>
      <div className="mt-2 flex gap-2">
        <Input placeholder={t.driver.reason} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        <Button tone="secondary" disabled={!f.start_date} onClick={() => void add()}>
          {dr.addLeave}
        </Button>
      </div>
    </Card>
  );
}
