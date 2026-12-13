"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate } from "@/lib/format";

import { Empty, Loading, PageHeader, Select, Table, Td } from "../ui";
import { DocStatusBadge } from "./badges";
import type { VehicleDocument } from "./types";

export function DocumentsPage() {
  const { t, lang, href, openFile } = useAdmin();
  const [status, setStatus] = useState("expiring");
  const [docType, setDocType] = useState("");
  const params = new URLSearchParams({ ordering: "expires_on" });
  if (status) params.set("status", status);
  if (docType) params.set("doc_type", docType);
  const { data, loading } = useResource<Page<VehicleDocument>>(`/fleet/documents/?${params}`);
  const d = t.fleet.doc;

  return (
    <>
      <PageHeader title={t.admin.nav.documents} />
      <div className="mb-4 flex flex-wrap gap-2">
        <Select
          className="max-w-48"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
          options={{ expiring: d.filterExpiring, expired: d.filterExpired }}
          placeholder={t.ui.all}
        />
        <Select className="max-w-60" value={docType} onChange={(e) => setDocType(e.target.value)} options={t.fleet.choices.doc_type} placeholder={t.ui.all} />
      </div>
      {loading && !data ? (
        <Loading />
      ) : data?.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <Table head={[t.fleet.fields.registration_no, d.type, d.reference_no, d.expires_on, ""]}>
          {data?.results.map((doc) => (
            <tr key={doc.id}>
              <Td>
                <Link href={href(`/fleet/vehicles/${doc.vehicle}`)} className="font-medium hover:underline">
                  {doc.vehicle_registration}
                </Link>
              </Td>
              <Td>{t.fleet.choices.doc_type[doc.doc_type as keyof typeof t.fleet.choices.doc_type]}</Td>
              <Td>{doc.reference_no || "-"}</Td>
              <Td>
                {formatDate(doc.expires_on, lang)}
                <span className="mt-1 block">
                  <DocStatusBadge status={doc.status} daysLeft={doc.days_left} />
                </span>
              </Td>
              <Td>
                {doc.file_url && (
                  <button type="button" className="text-sm underline" onClick={() => void openFile(doc.file_url!)}>
                    {t.ui.download}
                  </button>
                )}
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
