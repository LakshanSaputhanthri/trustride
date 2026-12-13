"use client";

import { useState } from "react";

import { Alert, apiErrors, Button, Card, Empty, Field, Input, Loading } from "@/components/admin/ui";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate } from "@/lib/format";

import type { OwnLeave } from "./types";

export function LeavePage() {
  const { t, request, lang } = useAdmin();
  const d = t.driver;
  const { data, reload } = useResource<OwnLeave[]>("/driver/leaves/");
  const [f, setF] = useState({ start_date: "", end_date: "", reason: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await request("/driver/leaves/", { body: { ...f, end_date: f.end_date || f.start_date } });
      setF({ start_date: "", end_date: "", reason: "" });
      reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: number) {
    setError(null);
    try {
      await request(`/driver/leaves/${id}/`, { method: "DELETE" });
      reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(Object.values(r.fields)[0] ?? r.general);
    }
  }

  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" });
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-semibold">{d.leaveTitle}</h1>
      <p className="text-sm text-zinc-600">{d.leaveHint}</p>
      {error && <Alert>{error}</Alert>}
      <Card>
        <form onSubmit={add} className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-3">
            <Field label={d.from}>
              <Input type="date" required min={today} value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} />
            </Field>
            <Field label={d.to}>
              <Input type="date" min={f.start_date || today} value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} />
            </Field>
          </div>
          <Field label={d.reason}>
            <Input value={f.reason} maxLength={200} onChange={(e) => setF({ ...f, reason: e.target.value })} />
          </Field>
          <Button type="submit" className="py-3" disabled={busy || !f.start_date}>
            {d.addLeave}
          </Button>
        </form>
      </Card>
      {!data ? (
        <Loading />
      ) : data.length === 0 ? (
        <Empty>{d.noLeave}</Empty>
      ) : (
        <ul className="flex flex-col gap-2">
          {data.map((l) => (
            <li key={l.id} className="flex items-center justify-between rounded-xl border border-zinc-200 bg-white p-3 text-sm">
              <span>
                <span className="font-medium">
                  {formatDate(l.start_date, lang)}
                  {l.end_date !== l.start_date && ` – ${formatDate(l.end_date, lang)}`}
                </span>
                {l.reason && <span className="block text-zinc-500">{l.reason}</span>}
              </span>
              {l.start_date > today && (
                <Button tone="ghost" onClick={() => void remove(l.id)}>
                  {d.remove}
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
