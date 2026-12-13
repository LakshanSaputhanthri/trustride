"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Empty, Field, Input, Select, Table, Td, Textarea } from "../ui";
import { DocStatusBadge } from "./badges";
import type { Vehicle, VehicleDocument } from "./types";

const EXPIRING = new Set(["revenue_licence", "insurance", "emission_test", "fitness"]);

export function DocumentsTab({ vehicle, onChange }: { vehicle: Vehicle; onChange: () => void }) {
  const { t, lang, request, openFile, isAdmin } = useAdmin();
  const { data, reload } = useResource<Page<VehicleDocument>>(`/fleet/documents/?vehicle=${vehicle.id}&ordering=-expires_on`);
  const [adding, setAdding] = useState(false);
  const d = t.fleet.doc;

  async function remove(doc: VehicleDocument) {
    if (!window.confirm(t.ui.confirmDelete)) return;
    await request(`/fleet/documents/${doc.id}/`, { method: "DELETE" });
    reload();
    onChange();
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        {!adding && <Button onClick={() => setAdding(true)}>{d.add}</Button>}
      </div>
      {adding && (
        <DocumentForm
          vehicleId={vehicle.id}
          onDone={(saved) => {
            setAdding(false);
            if (saved) {
              reload();
              onChange();
            }
          }}
        />
      )}
      {data && data.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <Table head={[d.type, d.reference_no, d.provider, d.expires_on, "", ""]}>
          {data?.results.map((doc) => (
            <tr key={doc.id}>
              <Td className="font-medium">{t.fleet.choices.doc_type[doc.doc_type as keyof typeof t.fleet.choices.doc_type]}</Td>
              <Td>{doc.reference_no || "-"}</Td>
              <Td>{doc.provider || "-"}</Td>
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
              <Td className="text-right">
                {isAdmin && (
                  <Button tone="danger" onClick={() => void remove(doc)}>
                    {t.ui.delete}
                  </Button>
                )}
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

function DocumentForm({ vehicleId, onDone }: { vehicleId: number; onDone: (saved: boolean) => void }) {
  const { t, request } = useAdmin();
  const d = t.fleet.doc;
  const [docType, setDocType] = useState("insurance");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    fd.set("vehicle", String(vehicleId));
    for (const key of ["issued_on", "expires_on"]) if (!fd.get(key)) fd.delete(key);
    const file = fd.get("file");
    if (file instanceof File && file.size === 0) fd.delete("file");
    setBusy(true);
    setErrors({});
    setGeneral(null);
    try {
      await request("/fleet/documents/", { body: fd });
      onDone(true);
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setErrors(r.fields);
      setGeneral(r.general);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={d.add}>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {general && <div className="sm:col-span-full"><Alert>{general}</Alert></div>}
        <Field label={d.type} error={errors.doc_type}>
          <Select name="doc_type" value={docType} onChange={(e) => setDocType(e.target.value)} options={t.fleet.choices.doc_type} />
        </Field>
        <Field label={d.reference_no} error={errors.reference_no}>
          <Input name="reference_no" />
        </Field>
        <Field label={d.provider} error={errors.provider}>
          <Input name="provider" />
        </Field>
        <Field label={d.issued_on} error={errors.issued_on}>
          <Input type="date" name="issued_on" />
        </Field>
        <Field label={d.expires_on} error={errors.expires_on}>
          <Input type="date" name="expires_on" required={EXPIRING.has(docType)} />
        </Field>
        <Field label={d.file} error={errors.file}>
          <Input type="file" name="file" accept=".pdf,.jpg,.jpeg,.png,.webp" />
        </Field>
        <Field label={d.notes} className="sm:col-span-full">
          <Textarea name="notes" rows={2} />
        </Field>
        <div className="flex justify-end gap-2 sm:col-span-full">
          <Button tone="secondary" onClick={() => onDone(false)}>
            {t.ui.cancel}
          </Button>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </div>
      </form>
    </Card>
  );
}
