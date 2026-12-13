"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate, formatKm, formatLKR, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Empty, Field, Input, Select, Table, Td, Textarea } from "../ui";
import type { ServiceRecord, Vehicle } from "./types";

export function ServicesTab({ vehicle, onChange }: { vehicle: Vehicle; onChange: () => void }) {
  const { t, lang, openFile } = useAdmin();
  const { data, reload } = useResource<Page<ServiceRecord>>(`/fleet/services/?vehicle=${vehicle.id}`);
  const [adding, setAdding] = useState(false);
  const s = t.fleet.svc;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">{!adding && <Button onClick={() => setAdding(true)}>{s.add}</Button>}</div>
      {adding && (
        <ServiceForm
          vehicle={vehicle}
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
        <Table head={[s.date, s.type, s.odometer_km, s.garage, s.cost, s.next_km, ""]}>
          {data?.results.map((r) => (
            <tr key={r.id}>
              <Td>{formatDate(r.service_date, lang)}</Td>
              <Td>
                {t.fleet.choices.service_type[r.service_type as keyof typeof t.fleet.choices.service_type]}
                {r.description && <span className="block max-w-xs text-xs text-zinc-500">{r.description}</span>}
              </Td>
              <Td>{formatKm(r.odometer_km)}</Td>
              <Td>{r.garage || "-"}</Td>
              <Td>{formatLKR(r.cost_cents)}</Td>
              <Td>
                {formatKm(r.next_service_km)}
                <span className="block text-xs text-zinc-500">{formatDate(r.next_service_date, lang)}</span>
              </Td>
              <Td>
                {r.invoice_url && (
                  <button type="button" className="text-sm underline" onClick={() => void openFile(r.invoice_url!)}>
                    {s.invoice}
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

function ServiceForm({ vehicle, onDone }: { vehicle: Vehicle; onDone: (saved: boolean) => void }) {
  const { t, request } = useAdmin();
  const s = t.fleet.svc;
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const today = new Date().toISOString().slice(0, 10);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fd = new FormData(e.currentTarget);
    fd.set("vehicle", String(vehicle.id));
    const cost = rupeesToCents(String(fd.get("cost") ?? ""));
    fd.delete("cost");
    fd.set("cost_cents", String(cost ?? 0));
    for (const key of ["next_service_km", "next_service_date"]) if (!fd.get(key)) fd.delete(key);
    const file = fd.get("invoice");
    if (file instanceof File && file.size === 0) fd.delete("invoice");
    setBusy(true);
    setErrors({});
    setGeneral(null);
    try {
      await request("/fleet/services/", { body: fd });
      onDone(true);
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setErrors({ ...r.fields, cost: r.fields.cost_cents });
      setGeneral(r.general);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card title={s.add}>
      <form onSubmit={submit} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {general && <div className="sm:col-span-full"><Alert>{general}</Alert></div>}
        <Field label={s.type}>
          <Select name="service_type" defaultValue="regular" options={t.fleet.choices.service_type} />
        </Field>
        <Field label={s.date} error={errors.service_date}>
          <Input type="date" name="service_date" defaultValue={today} required />
        </Field>
        <Field label={s.odometer_km} error={errors.odometer_km}>
          <Input type="number" min={0} name="odometer_km" defaultValue={vehicle.current_odometer_km} required />
        </Field>
        <Field label={s.garage}>
          <Input name="garage" />
        </Field>
        <Field label={s.cost} error={errors.cost}>
          <Input type="number" min={0} step="0.01" name="cost" />
        </Field>
        <Field label={s.invoice} error={errors.invoice}>
          <Input type="file" name="invoice" accept=".pdf,.jpg,.jpeg,.png,.webp" />
        </Field>
        <Field label={s.next_km} hint={s.nextHint} error={errors.next_service_km}>
          <Input type="number" min={0} name="next_service_km" />
        </Field>
        <Field label={s.next_date} hint={s.nextHint} error={errors.next_service_date}>
          <Input type="date" name="next_service_date" />
        </Field>
        <Field label={s.description} className="sm:col-span-full">
          <Textarea name="description" rows={2} />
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
