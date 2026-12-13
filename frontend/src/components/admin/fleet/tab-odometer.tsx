"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate, formatKm } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Field, Input, Select, Table, Td } from "../ui";
import type { OdometerReading, Vehicle } from "./types";

export function OdometerTab({ vehicle, onChange }: { vehicle: Vehicle; onChange: () => void }) {
  const { t, lang, request, isAdmin } = useAdmin();
  const { data, reload } = useResource<Page<OdometerReading>>(`/fleet/odometer/?vehicle=${vehicle.id}`);
  const o = t.fleet.odo;
  const [reading, setReading] = useState("");
  const [source, setSource] = useState("manual");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await request("/fleet/odometer/", {
        body: { vehicle: vehicle.id, reading_km: Number(reading), source, note },
      });
      setReading("");
      setNote("");
      reload();
      onChange();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(r.fields.reading_km ?? r.fields.source ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  const sources = Object.entries(t.fleet.choices.odo_source).filter(
    ([k]) => k === "manual" || (k === "correction" && isAdmin),
  ) as [string, string][];

  return (
    <div className="flex flex-col gap-4">
      <Card title={o.add}>
        <form onSubmit={submit} className="flex flex-wrap items-end gap-3">
          <Field label={o.reading}>
            <Input type="number" min={0} value={reading} onChange={(e) => setReading(e.target.value)} placeholder={String(vehicle.current_odometer_km)} required />
          </Field>
          <Field label={o.source}>
            <Select value={source} onChange={(e) => setSource(e.target.value)} options={sources} />
          </Field>
          <Field label={o.note} className="min-w-48 flex-1">
            <Input value={note} onChange={(e) => setNote(e.target.value)} maxLength={200} />
          </Field>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </form>
        {isAdmin && <p className="mt-2 text-xs text-zinc-500">{o.correctionHint}</p>}
        {error && <div className="mt-3"><Alert>{error}</Alert></div>}
      </Card>
      <Table head={[o.when, o.reading, o.source, o.recordedBy, o.note]}>
        {data?.results.map((r) => (
          <tr key={r.id}>
            <Td>{formatDate(r.recorded_at, lang)}</Td>
            <Td className="font-medium">{formatKm(r.reading_km)}</Td>
            <Td>{t.fleet.choices.odo_source[r.source as keyof typeof t.fleet.choices.odo_source]}</Td>
            <Td>{r.recorded_by_name ?? "-"}</Td>
            <Td>{r.note}</Td>
          </tr>
        ))}
      </Table>
    </div>
  );
}
