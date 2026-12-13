"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { fill } from "@/lib/i18n";

import { Alert, Badge, Checkbox, Empty, Input, LinkButton, Loading, PageHeader, Table, Td } from "../ui";
import type { Driver } from "./types";

export function LicenceBadge({ d }: { d: Pick<Driver, "licence_status" | "licence_days_left"> }) {
  const { t } = useAdmin();
  const tone = { ok: "green", expiring: "amber", expired: "red", missing: "zinc" } as const;
  return <Badge tone={tone[d.licence_status]}>{fill(t.drivers.licenceStatus[d.licence_status], { days: d.licence_days_left ?? 0 })}</Badge>;
}

export function DriverList() {
  const { t, href, isAdmin } = useAdmin();
  const dr = t.drivers;
  const [search, setSearch] = useState("");
  const [activeOnly, setActiveOnly] = useState(true);
  const params = new URLSearchParams({ page_size: "100" });
  if (search) params.set("search", search);
  if (activeOnly) params.set("active", "true");
  const { data, error } = useResource<Page<Driver>>(`/drivers/?${params}`);

  return (
    <>
      <PageHeader title={dr.title} actions={isAdmin ? <LinkButton href={href("/drivers/new")}>{dr.add}</LinkButton> : null} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Input className="max-w-xs" placeholder={t.ui.search} value={search} onChange={(e) => setSearch(e.target.value)} />
        <Checkbox label={dr.activeOnly} checked={activeOnly} onChange={(e) => setActiveOnly(e.target.checked)} />
      </div>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <Table head={[dr.cols.name, dr.cols.phone, dr.cols.licence, dr.cols.type, dr.cols.trips]}>
          {data.results.map((d) => (
            <tr key={d.id}>
              <Td>
                <Link href={href(`/drivers/${d.id}`)} className="font-medium underline">
                  {d.full_name || d.phone}
                </Link>
                {!d.is_active && <span className="ml-2 text-xs text-zinc-500">({dr.inactive})</span>}
              </Td>
              <Td>{d.phone}</Td>
              <Td>
                <LicenceBadge d={d} />
              </Td>
              <Td>{dr.employment[d.employment_type]}</Td>
              <Td>{d.upcoming_trips}</Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
