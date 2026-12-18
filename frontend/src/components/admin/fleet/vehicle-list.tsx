"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatKm, formatLKR } from "@/lib/format";
import { vehiclePrices } from "@/lib/vehicle-prices";

import { Alert, Button, Empty, Input, LinkButton, Loading, PageHeader, Select, Table, Td } from "../ui";
import { ComplianceBadge, ServiceBadge, VehicleStatusBadge } from "./badges";
import type { Vehicle } from "./types";

export function VehicleList() {
  const { t, href } = useAdmin();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const params = new URLSearchParams({ page: String(page) });
  if (search) params.set("search", search);
  if (status) params.set("status", status);
  const { data, error, loading } = useResource<Page<Vehicle>>(`/fleet/vehicles/?${params}`);
  const f = t.fleet.fields;

  return (
    <>
      <PageHeader
        title={t.admin.nav.vehicles}
        actions={<LinkButton href={href("/fleet/vehicles/new")}>{t.fleet.addVehicle}</LinkButton>}
      />
      <div className="mb-4 flex flex-wrap gap-2">
        <Input
          className="max-w-xs"
          placeholder={t.ui.search}
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            setPage(1);
          }}
        />
        <Select
          className="max-w-48"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value);
            setPage(1);
          }}
          options={t.fleet.choices.status}
          placeholder={t.ui.all}
        />
      </div>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {loading && !data ? (
        <Loading />
      ) : data && data.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        data && (
          <>
            <Table head={[f.registration_no, f.model, f.daily_rates, f.odometer, f.status, t.fleet.tabs.documents, t.fleet.tabs.services]}>
              {data.results.map((v) => (
                <tr key={v.id} className="hover:bg-zinc-50">
                  <Td>
                    <Link href={href(`/fleet/vehicles/${v.id}`)} className="font-medium underline-offset-2 hover:underline">
                      {v.registration_no}
                    </Link>
                    {v.ownership === "partner" && <span className="block text-xs text-zinc-500">{t.fleet.choices.ownership.partner}</span>}
                  </Td>
                  <Td>
                    {v.make} {v.model} {v.year ?? ""}
                    <span className="block text-xs text-zinc-500">{t.fleet.choices.category[v.category as keyof typeof t.fleet.choices.category]}</span>
                  </Td>
                  <Td>
                    {vehiclePrices(v, t.site).map((p) => (
                      <span key={p.label} className="block">
                        {formatLKR(p.cents)} <span className="text-xs text-zinc-500">{p.label}</span>
                      </span>
                    ))}
                    <span className="block text-xs text-zinc-500">
                      {v.km_limit_per_day ? `${v.km_limit_per_day} km/day` : "∞"}
                    </span>
                  </Td>
                  <Td>{formatKm(v.current_odometer_km)}</Td>
                  <Td>
                    <VehicleStatusBadge status={v.status} />
                  </Td>
                  <Td>
                    <ComplianceBadge problems={v.compliance_problems} />
                  </Td>
                  <Td>
                    <ServiceBadge due={v.service_due} />
                  </Td>
                </tr>
              ))}
            </Table>
            {(data.next || data.previous) && (
              <div className="mt-4 flex justify-end gap-2">
                <Button tone="secondary" disabled={!data.previous} onClick={() => setPage((p) => p - 1)}>
                  {t.ui.previous}
                </Button>
                <Button tone="secondary" disabled={!data.next} onClick={() => setPage((p) => p + 1)}>
                  {t.ui.next}
                </Button>
              </div>
            )}
          </>
        )
      )}
    </>
  );
}
