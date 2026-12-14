"use client";

import Link from "next/link";
import { useState } from "react";

import { PayslipDocument } from "@/components/payroll/payslip-document";
import type { Line, Payslip } from "@/components/payroll/types";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { centsToRupees, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, Loading, Select } from "../ui";

export function PayslipAdmin({ id }: { id: string }) {
  const { t, href } = useAdmin();
  const { data, error, reload } = useResource<Payslip>(`/payroll/payslips/${id}/`);
  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  const draft = data.run_status === "draft";
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between print:hidden">
        <Link href={href(`/payroll/runs/${data.run}`)} className="text-sm text-zinc-500">
          ← {t.payroll.title}
        </Link>
        <Button tone="secondary" onClick={() => window.print()}>
          {t.payroll.print}
        </Button>
      </div>
      <div className="grid gap-4 lg:grid-cols-[3fr_2fr] print:block">
        <PayslipDocument slip={data} />
        <div className="flex flex-col gap-4 print:hidden">
          {draft && <ExtraLines key={JSON.stringify(data.adjustments)} slip={data} onSaved={reload} />}
          {!draft && !data.paid_at && <MarkPaid slip={data} onSaved={reload} />}
        </div>
      </div>
    </div>
  );
}

type Row = { name: string; amount: string; kind: "earning" | "deduction"; epf: boolean };

function ExtraLines({ slip, onSaved }: { slip: Payslip; onSaved: () => void }) {
  const { t, request } = useAdmin();
  const p = t.payroll;
  const [rows, setRows] = useState<Row[]>(
    slip.adjustments.map((a: Line) => ({ name: a.name, amount: centsToRupees(a.amount_cents), kind: a.kind ?? "earning", epf: Boolean(a.epf) })),
  );
  const [problem, setProblem] = useState<string | null>(null);
  const set = (i: number, patch: Partial<Row>) => setRows(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));

  async function save() {
    setProblem(null);
    const adjustments = rows
      .filter((r) => r.name.trim() && rupeesToCents(r.amount))
      .map((r) => ({ name: r.name.trim(), amount_cents: rupeesToCents(r.amount), kind: r.kind, epf: r.kind === "earning" && r.epf }));
    try {
      await request(`/payroll/payslips/${slip.id}/adjustments/`, { body: { adjustments } });
      onSaved();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(r.fields)[0] ?? r.general);
    }
  }

  return (
    <Card title={p.extraLines}>
      <p className="mb-3 text-sm text-zinc-500">{p.extraHint}</p>
      {problem && <Alert>{problem}</Alert>}
      <div className="flex flex-col gap-3">
        {rows.map((r, i) => (
          <div key={i} className="flex flex-col gap-2 rounded-lg border border-zinc-200 p-2">
            <div className="flex gap-2">
              <Select value={r.kind} onChange={(e) => set(i, { kind: e.target.value as Row["kind"] })} options={{ earning: p.earning, deduction: p.deduction }} />
              <Input type="number" min={0} step="0.01" placeholder={p.allowanceAmount} value={r.amount} onChange={(e) => set(i, { amount: e.target.value })} />
            </div>
            <Input placeholder={p.allowanceName} value={r.name} onChange={(e) => set(i, { name: e.target.value })} />
            <div className="flex items-center justify-between">
              {r.kind === "earning" ? <Checkbox label={p.allowanceEpf} checked={r.epf} onChange={(e) => set(i, { epf: e.target.checked })} /> : <span />}
              <Button tone="ghost" onClick={() => setRows(rows.filter((_, j) => j !== i))}>
                {p.remove}
              </Button>
            </div>
          </div>
        ))}
        <div className="flex gap-2">
          <Button tone="secondary" onClick={() => setRows([...rows, { name: "", amount: "", kind: "earning", epf: false }])}>
            {p.addLine}
          </Button>
          <Button onClick={() => void save()}>{p.saveLines}</Button>
        </div>
      </div>
    </Card>
  );
}

function MarkPaid({ slip, onSaved }: { slip: Payslip; onSaved: () => void }) {
  const { t, request } = useAdmin();
  const p = t.payroll;
  const [method, setMethod] = useState("bank_transfer");
  const [ref, setRef] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  async function pay() {
    setProblem(null);
    try {
      await request(`/payroll/payslips/${slip.id}/pay/`, { body: { method, ref } });
      onSaved();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(r.fields)[0] ?? r.general);
    }
  }
  return (
    <Card title={p.markPaid}>
      {problem && <Alert>{problem}</Alert>}
      <div className="flex flex-col gap-3">
        <Field label={p.paymentMethod}>
          <Select value={method} onChange={(e) => setMethod(e.target.value)} options={p.method} />
        </Field>
        <Field label={p.reference}>
          <Input value={ref} maxLength={100} onChange={(e) => setRef(e.target.value)} />
        </Field>
        <div>
          <Button onClick={() => void pay()}>{p.markPaid}</Button>
        </div>
      </div>
    </Card>
  );
}
