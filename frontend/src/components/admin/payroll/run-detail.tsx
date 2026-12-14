"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import type { Payslip } from "@/components/payroll/types";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatLKR, formatMonth } from "@/lib/format";

import { Alert, apiErrors, Badge, Button, Card, Empty, Loading, PageHeader, Table, Td } from "../ui";
import type { PayrollRun } from "./types";

export function RunDetail({ id }: { id: string }) {
  const { t, href, request, openFile, lang } = useAdmin();
  const p = t.payroll;
  const router = useRouter();
  const run = useResource<PayrollRun>(`/payroll/runs/${id}/`);
  const slips = useResource<Payslip[]>(`/payroll/runs/${id}/payslips/`);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(path: string, method: "POST" | "DELETE" = "POST") {
    setBusy(true);
    setProblem(null);
    try {
      await request(`/payroll/runs/${id}/${path}`, { method });
      if (method === "DELETE") {
        router.push(href("/payroll"));
        return;
      }
      run.reload();
      slips.reload();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(r.fields)[0] ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  if (run.error && !run.data) return <Alert>{t.auth.genericError}</Alert>;
  if (!run.data) return <Loading />;
  const r = run.data;
  const draft = r.status === "draft";
  const tot = r.totals;
  const stat = (label: string, cents: number) => (
    <div>
      <p className="text-xs text-zinc-500">{label}</p>
      <p className="text-lg font-semibold tabular-nums">{formatLKR(cents)}</p>
    </div>
  );

  return (
    <>
      <PageHeader
        back={<Link href={href("/payroll")}>← {p.title}</Link>}
        title={formatMonth(r.year, r.month, lang)}
        actions={<Badge tone={draft ? "amber" : "green"}>{p.status[r.status]}</Badge>}
      />
      {problem && (
        <div className="mb-4">
          <Alert>{problem}</Alert>
        </div>
      )}
      <Card className="mb-4">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
          {stat(p.gross, tot.gross_cents)}
          {stat(p.deductions, tot.deductions_cents)}
          {stat(p.net, tot.net_cents)}
          {stat(p.epfEmployee, tot.epf_employee_cents)}
          {stat(p.epfEmployer, tot.epf_employer_cents)}
          {stat(p.etf, tot.etf_cents)}
        </div>
        <p className="mt-3 text-sm">
          {p.epfTotal}: <span className="font-semibold">{formatLKR(tot.epf_total_cents)}</span>
        </p>
      </Card>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {draft && (
          <>
            <Button tone="secondary" disabled={busy} onClick={() => void act("recalculate/")}>
              {p.recalculate}
            </Button>
            <Button disabled={busy || tot.count === 0} onClick={() => void act("finalize/")}>
              {p.finalize}
            </Button>
          </>
        )}
        <Button tone="secondary" onClick={() => openFile(`/payroll/runs/${id}/export/`)}>
          {p.exportCsv}
        </Button>
        {draft && (
          <Button tone="ghost" disabled={busy} onClick={() => void act("", "DELETE")}>
            {p.deleteRun}
          </Button>
        )}
      </div>
      {draft && <p className="mb-4 text-sm text-zinc-500">{p.recalculateHint} {p.finalizeHint}</p>}
      {!slips.data ? (
        <Loading />
      ) : slips.data.length === 0 ? (
        <Empty>{p.noPeople}</Empty>
      ) : (
        <Table head={[p.cols.name, p.gross, p.deductions, p.net, p.epfEmployer, p.etf, ""]}>
          {slips.data.map((s) => (
            <tr key={s.id}>
              <Td>
                <Link href={href(`/payroll/payslips/${s.id}`)} className="font-medium underline">
                  {s.employee_name}
                </Link>
                {s.designation && <span className="block text-xs text-zinc-500">{s.designation}</span>}
              </Td>
              <Td>{formatLKR(s.gross_cents)}</Td>
              <Td>{formatLKR(s.deductions_cents)}</Td>
              <Td className="font-semibold">{formatLKR(s.net_cents)}</Td>
              <Td>{formatLKR(s.epf_employer_cents)}</Td>
              <Td>{formatLKR(s.etf_cents)}</Td>
              <Td>{!draft && <Badge tone={s.paid_at ? "green" : "zinc"}>{s.paid_at ? p.paid : p.unpaid}</Badge>}</Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
