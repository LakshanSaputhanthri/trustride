"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate, formatLKR, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Empty, Field, Input, Select, Table, Td } from "../ui";
import type { Agreement, PartnerOwner, Vehicle } from "./types";

export function AgreementTab({ vehicle, onChange }: { vehicle: Vehicle; onChange: () => void }) {
  const { t, lang, isAdmin, openFile } = useAdmin();
  const { data, reload } = useResource<Page<Agreement>>(`/fleet/agreements/?vehicle=${vehicle.id}`);
  const [adding, setAdding] = useState(false);
  const a = t.fleet.agreement;

  const payout = (ag: Agreement) =>
    ag.payout_type === "percent" ? `${Number(ag.owner_percent)}%` : `${formatLKR(ag.monthly_amount_cents)} / month`;

  return (
    <div className="flex flex-col gap-4">
      {vehicle.current_agreement ? null : <Alert>{a.none}</Alert>}
      {isAdmin && !adding && (
        <div className="flex justify-end">
          <Button onClick={() => setAdding(true)}>{a.add}</Button>
        </div>
      )}
      {adding && (
        <AgreementForm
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
      <h2 className="text-sm font-semibold text-zinc-700">{a.history}</h2>
      {data && data.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <Table head={[t.fleet.fields.owner, a.payout_type, a.start_date, a.end_date, ""]}>
          {data?.results.map((ag) => (
            <tr key={ag.id}>
              <Td className="font-medium">{ag.owner_name}</Td>
              <Td>{payout(ag)}</Td>
              <Td>{formatDate(ag.start_date, lang)}</Td>
              <Td>{ag.end_date ? formatDate(ag.end_date, lang) : "∞"}</Td>
              <Td>
                {ag.document_url && (
                  <button type="button" className="text-sm underline" onClick={() => void openFile(ag.document_url!)}>
                    {t.ui.download}
                  </button>
                )}
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </div>
  );
}

function AgreementForm({ vehicleId, onDone }: { vehicleId: number; onDone: (saved: boolean) => void }) {
  const { t, request } = useAdmin();
  const a = t.fleet.agreement;
  const owners = useResource<Page<PartnerOwner>>("/fleet/partners/?is_active=true&page_size=100");
  const [payout, setPayout] = useState("percent");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    fd.set("vehicle", String(vehicleId));
    if (payout === "fixed_monthly") {
      fd.set("monthly_amount_cents", String(rupeesToCents(String(fd.get("monthly_amount") ?? "")) ?? ""));
      fd.delete("owner_percent");
    }
    fd.delete("monthly_amount");
    if (!fd.get("end_date")) fd.delete("end_date");
    if (!fd.get("monthly_amount_cents")) fd.delete("monthly_amount_cents");
    const file = fd.get("document");
    if (file instanceof File && file.size === 0) fd.delete("document");
    setBusy(true);
    setErrors({});
    setGeneral(null);
    try {
      await request("/fleet/agreements/", { body: fd });
      onDone(true);
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setErrors({ ...r.fields, monthly_amount: r.fields.monthly_amount_cents });
      setGeneral(r.general);
    } finally {
      setBusy(false);
    }
  }

  const ownerOptions: [string, string][] = (owners.data?.results ?? []).map((o) => [String(o.id), o.name]);
  return (
    <Card title={a.add}>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {general && <div className="sm:col-span-full"><Alert>{general}</Alert></div>}
        <Field label={t.fleet.fields.owner} error={errors.owner}>
          <Select name="owner" options={ownerOptions} placeholder="—" required />
        </Field>
        <Field label={a.payout_type}>
          <Select name="payout_type" value={payout} onChange={(e) => setPayout(e.target.value)} options={t.fleet.choices.payout_type} />
        </Field>
        {payout === "percent" ? (
          <Field label={a.owner_percent} error={errors.owner_percent}>
            <Input type="number" name="owner_percent" min={0.01} max={100} step="0.01" required />
          </Field>
        ) : (
          <Field label={a.monthly_amount} error={errors.monthly_amount}>
            <Input type="number" name="monthly_amount" min={0} step="0.01" required />
          </Field>
        )}
        <Field label={a.start_date} error={errors.start_date}>
          <Input type="date" name="start_date" required />
        </Field>
        <Field label={a.end_date} error={errors.end_date}>
          <Input type="date" name="end_date" />
        </Field>
        <Field label={t.fleet.doc.file} error={errors.document}>
          <Input type="file" name="document" accept=".pdf,.jpg,.jpeg,.png,.webp" />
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
