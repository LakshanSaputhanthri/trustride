"use client";

import Link from "next/link";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate, formatKm } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Badge, Card, Loading, PageHeader } from "./ui";

type Summary = {
  vehicles: { total: number; by_status: Record<string, number> };
  documents: {
    expired: number;
    expiring: number;
    items: { document_id: number; vehicle_id: number; registration_no: string; doc_type: string; expires_on: string; days_left: number }[];
  };
  services: {
    overdue: number;
    due_soon: number;
    items: { vehicle_id: number; registration_no: string; status: string; next_km: number | null; next_date: string | null }[];
  };
};

export function Dashboard() {
  const { t, lang, href } = useAdmin();
  const { data } = useResource<Summary>("/fleet/summary/");
  const s = t.fleet.summary;
  if (!data) return <Loading />;

  const stats = [
    { label: s.vehicles, value: data.vehicles.total, tone: "text-zinc-900" },
    { label: s.expired, value: data.documents.expired, tone: data.documents.expired ? "text-red-600" : "text-zinc-900" },
    { label: s.expiring, value: data.documents.expiring, tone: data.documents.expiring ? "text-amber-600" : "text-zinc-900" },
    { label: s.serviceOverdue, value: data.services.overdue, tone: data.services.overdue ? "text-red-600" : "text-zinc-900" },
    { label: s.serviceDueSoon, value: data.services.due_soon, tone: data.services.due_soon ? "text-amber-600" : "text-zinc-900" },
  ];
  const nothing = data.documents.items.length === 0 && data.services.items.length === 0;

  return (
    <>
      <PageHeader title={t.admin.nav.dashboard} />
      <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
        {stats.map((st) => (
          <div key={st.label} className="rounded-xl border border-zinc-200 bg-white p-4">
            <div className="text-xs text-zinc-500">{st.label}</div>
            <div className={`mt-1 text-2xl font-semibold tabular-nums ${st.tone}`}>{st.value}</div>
          </div>
        ))}
      </div>
      <Card title={s.attention}>
        {nothing ? (
          <p className="text-sm text-zinc-500">{s.allGood}</p>
        ) : (
          <ul className="divide-y divide-zinc-100 text-sm">
            {data.documents.items.map((d) => (
              <li key={`d${d.document_id}`} className="flex items-center justify-between gap-3 py-2">
                <Link href={href(`/fleet/vehicles/${d.vehicle_id}`)} className="font-medium hover:underline">
                  {d.registration_no}
                </Link>
                <span className="flex-1 text-zinc-600">{t.fleet.choices.doc_type[d.doc_type as keyof typeof t.fleet.choices.doc_type]}</span>
                <span className="text-zinc-500">{formatDate(d.expires_on, lang)}</span>
                <Badge tone={d.days_left < 0 ? "red" : d.days_left <= 7 ? "amber" : "blue"}>
                  {d.days_left < 0 ? fill(s.expiredAgo, { days: -d.days_left }) : fill(s.daysLeft, { days: d.days_left })}
                </Badge>
              </li>
            ))}
            {data.services.items.map((sv) => (
              <li key={`s${sv.vehicle_id}`} className="flex items-center justify-between gap-3 py-2">
                <Link href={href(`/fleet/vehicles/${sv.vehicle_id}`)} className="font-medium hover:underline">
                  {sv.registration_no}
                </Link>
                <span className="flex-1 text-zinc-600">
                  {fill(t.fleet.service.nextDue, { km: formatKm(sv.next_km), date: formatDate(sv.next_date, lang) })}
                </span>
                <Badge tone={sv.status === "overdue" ? "red" : "amber"}>{t.fleet.service[sv.status as "overdue" | "due_soon"]}</Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </>
  );
}
