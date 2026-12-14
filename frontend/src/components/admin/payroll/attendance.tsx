"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";

import { Alert, apiErrors, Badge, Button, Empty, Input, Loading, PageHeader, Select, Table, Td } from "../ui";

type Status = "present" | "half_day" | "absent" | "leave";
type SheetRow = {
  user: number;
  name: string;
  designation: string;
  record: { status: Status; check_in: string | null; check_out: string | null; note: string } | null;
  driver_leave: boolean;
  on_trip: boolean;
};
type Entry = { status: Status; check_in: string; check_out: string; note: string };

const today = () => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" });

export function AttendancePage() {
  const { t } = useAdmin();
  const [date, setDate] = useState(today());
  const { data, error, reload } = useResource<{ rows: SheetRow[] }>(`/payroll/attendance/sheet/?date=${date}`);
  const [message, setMessage] = useState<{ tone: "red" | "green"; text: string } | null>(null);
  return (
    <>
      <PageHeader title={t.attendance.title} />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Input
          type="date"
          className="w-44"
          max={today()}
          value={date}
          onChange={(e) => {
            if (!e.target.value) return;
            setDate(e.target.value);
            setMessage(null);
          }}
        />
        <p className="text-sm text-zinc-500">{t.attendance.hint}</p>
      </div>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {message && (
        <div className="mb-4">
          <Alert tone={message.tone}>{message.text}</Alert>
        </div>
      )}
      {!data ? (
        <Loading />
      ) : (
        <Sheet key={`${date}-${JSON.stringify(data.rows)}`} date={date} rows={data.rows} onSaved={reload} setMessage={setMessage} />
      )}
    </>
  );
}

function Sheet({
  date,
  rows,
  onSaved,
  setMessage,
}: {
  date: string;
  rows: SheetRow[];
  onSaved: () => void;
  setMessage: (m: { tone: "red" | "green"; text: string } | null) => void;
}) {
  const { t, request } = useAdmin();
  const a = t.attendance;
  const [entries, setEntries] = useState<Record<number, Entry>>(() =>
    Object.fromEntries(
      rows.map((r) => [
        r.user,
        {
          status: r.record?.status ?? (r.driver_leave ? "leave" : "present"),
          check_in: r.record?.check_in?.slice(0, 5) ?? "",
          check_out: r.record?.check_out?.slice(0, 5) ?? "",
          note: r.record?.note ?? "",
        },
      ]),
    ),
  );
  const [busy, setBusy] = useState(false);
  const set = (user: number, patch: Partial<Entry>) => setEntries({ ...entries, [user]: { ...entries[user], ...patch } });

  if (rows.length === 0) return <Empty>{a.empty}</Empty>;

  async function save() {
    setBusy(true);
    setMessage(null);
    const items = rows.map((r) => {
      const e = entries[r.user];
      return { user: r.user, status: e.status, check_in: e.check_in || null, check_out: e.check_out || null, note: e.note };
    });
    try {
      await request("/payroll/attendance/bulk/", { body: { date, items } });
      setMessage({ tone: "green", text: a.saved });
      onSaved();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setMessage({ tone: "red", text: Object.values(r.fields)[0] ?? r.general ?? t.auth.genericError });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Table head={[t.payroll.cols.name, "", a.checkIn, a.checkOut, a.note]}>
        {rows.map((r) => {
          const e = entries[r.user];
          return (
            <tr key={r.user}>
              <Td>
                <span className="font-medium">{r.name}</span>
                {r.designation && <span className="block text-xs text-zinc-500">{r.designation}</span>}
                <span className="mt-1 flex gap-1">
                  {r.on_trip && <Badge tone="blue">{a.onTrip}</Badge>}
                  {r.driver_leave && <Badge tone="amber">{a.driverLeave}</Badge>}
                </span>
              </Td>
              <Td>
                <Select value={e.status} onChange={(ev) => set(r.user, { status: ev.target.value as Status })} options={a.status} />
              </Td>
              <Td>
                <Input type="time" className="w-28" value={e.check_in} onChange={(ev) => set(r.user, { check_in: ev.target.value })} />
              </Td>
              <Td>
                <Input type="time" className="w-28" value={e.check_out} onChange={(ev) => set(r.user, { check_out: ev.target.value })} />
              </Td>
              <Td>
                <Input value={e.note} maxLength={200} onChange={(ev) => set(r.user, { note: ev.target.value })} />
              </Td>
            </tr>
          );
        })}
      </Table>
      <div className="flex gap-2">
        <Button disabled={busy} onClick={() => void save()}>
          {a.save}
        </Button>
        <Button
          tone="secondary"
          onClick={() => setEntries(Object.fromEntries(rows.map((r) => [r.user, { ...entries[r.user], status: "present" as Status }])))}
        >
          {a.allPresent}
        </Button>
      </div>
    </div>
  );
}
