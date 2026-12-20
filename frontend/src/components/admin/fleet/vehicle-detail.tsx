"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { ApiError } from "@/lib/api";
import { formatKm, formatLKR } from "@/lib/format";

import { Alert, Button, Card, Loading, PageHeader } from "../ui";
import { ComplianceBadge, ServiceBadge, VehicleStatusBadge } from "./badges";
import { AgreementTab } from "./tab-agreement";
import { DocumentsTab } from "./tab-documents";
import { OdometerTab } from "./tab-odometer";
import { PhotosTab } from "./tab-photos";
import { ServicesTab } from "./tab-services";
import type { Vehicle } from "./types";
import { VehicleForm } from "./vehicle-form";

type Tab = "overview" | "documents" | "services" | "odometer" | "agreement" | "photos";

export function VehicleDetail({ id }: { id: string }) {
  const { t, href } = useAdmin();
  const { data: v, error, reload } = useResource<Vehicle>(`/fleet/vehicles/${id}/`);
  // After adding a vehicle whose photo uploads failed, open Photos with a note.
  const params = useSearchParams();
  const photosFailed = params.get("photos") === "failed";
  const [tab, setTab] = useState<Tab>(params.get("tab") === "photos" ? "photos" : "overview");
  const [editing, setEditing] = useState(false);

  if (error) {
    const notFound = error instanceof ApiError && error.status === 404;
    return <Alert>{notFound ? "404" : t.auth.genericError}</Alert>;
  }
  if (!v) return <Loading />;

  const tabs: Tab[] = ["overview", "documents", "services", "odometer", ...(v.ownership === "partner" ? (["agreement"] as const) : []), "photos"];

  return (
    <>
      <PageHeader
        back={
          <Link href={href("/fleet/vehicles")} className="text-sm text-zinc-500 hover:underline">
            ← {t.admin.nav.vehicles}
          </Link>
        }
        title={`${v.registration_no} · ${v.make} ${v.model}`}
        actions={
          tab === "overview" && !editing ? (
            <Button tone="secondary" onClick={() => setEditing(true)}>
              {t.ui.edit}
            </Button>
          ) : null
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <VehicleStatusBadge status={v.status} />
        <ComplianceBadge problems={v.compliance_problems} />
        <ServiceBadge due={v.service_due} />
      </div>
      <nav className="mb-5 flex flex-wrap gap-1 border-b border-zinc-200">
        {tabs.map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === key ? "border-zinc-900 font-medium" : "border-transparent text-zinc-600 hover:text-zinc-900"}`}
          >
            {t.fleet.tabs[key]}
          </button>
        ))}
      </nav>

      {tab === "overview" &&
        (editing ? (
          <VehicleForm
            vehicle={v}
            onSaved={() => {
              setEditing(false);
              reload();
            }}
          />
        ) : (
          <Overview v={v} />
        ))}
      {tab === "documents" && <DocumentsTab vehicle={v} onChange={reload} />}
      {tab === "services" && <ServicesTab vehicle={v} onChange={reload} />}
      {tab === "odometer" && <OdometerTab vehicle={v} onChange={reload} />}
      {tab === "agreement" && <AgreementTab vehicle={v} onChange={reload} />}
      {tab === "photos" && photosFailed && (
        <div className="mb-4">
          <Alert>{t.fleet.photos.failed}</Alert>
        </div>
      )}
      {tab === "photos" && <PhotosTab vehicle={v} onChange={reload} />}
    </>
  );
}

function Overview({ v }: { v: Vehicle }) {
  const { t, lang } = useAdmin();
  const f = t.fleet.fields;
  const c = t.fleet.choices;
  const pick = <K extends keyof typeof c>(group: K, key: string) => (c[group] as Record<string, string>)[key] ?? key;
  const rows: [string, React.ReactNode][] = [
    [f.category, pick("category", v.category)],
    [f.year, v.year ?? "-"],
    [f.color, v.color || "-"],
    [f.transmission, pick("transmission", v.transmission)],
    [f.fuel_type, pick("fuel_type", v.fuel_type)],
    [f.seats, v.seats],
    [f.has_ac, v.has_ac ? t.ui.yes : t.ui.no],
    [f.ownership, pick("ownership", v.ownership)],
    [f.odometer, formatKm(v.current_odometer_km)],
  ];
  const pricing: [string, React.ReactNode][] = [
    [f.driver_option, pick("driver_option", v.driver_option)],
    ...(v.driver_option !== "required" ? [[f.daily_rate, formatLKR(v.daily_rate_cents)] as [string, React.ReactNode]] : []),
    ...(v.driver_option !== "self_drive"
      ? [[f.daily_rate_with_driver, formatLKR(v.daily_rate_with_driver_cents)] as [string, React.ReactNode]]
      : []),
    [f.km_limit_per_day, v.km_limit_per_day ? formatKm(v.km_limit_per_day) : "∞"],
    [f.extra_km_rate, formatLKR(v.extra_km_rate_cents)],
    [f.deposit, formatLKR(v.deposit_cents)],
    [f.show_on_website, v.show_on_website ? t.ui.yes : t.ui.no],
  ];
  const description = lang === "si" ? v.description_si || v.description_en : v.description_en || v.description_si;
  return (
    <div className="grid gap-5 md:grid-cols-2">
      <Card>
        <Dl rows={rows} />
      </Card>
      <Card>
        <Dl rows={pricing} />
        {v.current_agreement && (
          <p className="mt-4 border-t border-zinc-100 pt-3 text-sm">
            {f.owner}: <strong>{v.current_agreement.owner_name}</strong>
          </p>
        )}
      </Card>
      {description && (
        <Card className="md:col-span-2">
          <p className="whitespace-pre-line text-sm text-zinc-700">{description}</p>
        </Card>
      )}
    </div>
  );
}

export function Dl({ rows }: { rows: [string, React.ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
      {rows.map(([k, val]) => (
        <div key={k} className="contents">
          <dt className="text-zinc-500">{k}</dt>
          <dd className="font-medium">{val}</dd>
        </div>
      ))}
    </dl>
  );
}
