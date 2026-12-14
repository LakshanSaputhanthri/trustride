"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatLKR, formatMonth } from "@/lib/format";

import { Alert, apiErrors, Badge, Button, Card, Empty, Input, Loading, PageHeader, Table, Td } from "../ui";
import { PayrollTabs } from "./tabs";
import type { PayrollRun } from "./types";

function currentMonth() {
  const [y, m] = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" }).split("-");
  return `${y}-${m}`;
}

export function PayrollRuns() {
  const { t, href, request, lang } = useAdmin();
  const p = t.payroll;
  const router = useRouter();
  const { data, error } = useResource<Page<PayrollRun>>("/payroll/runs/");
  const [month, setMonth] = useState(currentMonth());
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create() {
    const [year, m] = month.split("-").map(Number);
    setBusy(true);
    setProblem(null);
    try {
      const run = await request<PayrollRun>("/payroll/runs/", { body: { year, month: m } });
      router.push(href(`/payroll/runs/${run.id}`));
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(r.fields)[0] ?? r.general);
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={p.title} />
      <PayrollTabs />
      <Card className="mb-4">
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">{p.runFor}</span>
            <Input type="month" max={currentMonth()} value={month} onChange={(e) => setMonth(e.target.value)} />
          </label>
          <Button disabled={busy || !month} onClick={() => void create()}>
            {p.run}
          </Button>
        </div>
        {problem && (
          <div className="mt-3">
            <Alert>{problem}</Alert>
          </div>
        )}
      </Card>
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {!data ? (
        <Loading />
      ) : data.results.length === 0 ? (
        <Empty>{p.noRuns}</Empty>
      ) : (
        <Table head={[p.runFor, p.people, p.gross, p.net, p.epfTotal, ""]}>
          {data.results.map((r) => (
            <tr key={r.id}>
              <Td>
                <Link href={href(`/payroll/runs/${r.id}`)} className="font-medium underline">
                  {formatMonth(r.year, r.month, lang)}
                </Link>
              </Td>
              <Td>{r.totals.count}</Td>
              <Td>{formatLKR(r.totals.gross_cents)}</Td>
              <Td>{formatLKR(r.totals.net_cents)}</Td>
              <Td>{formatLKR(r.totals.epf_total_cents)}</Td>
              <Td>
                <Badge tone={r.status === "finalized" ? "green" : "amber"}>{p.status[r.status]}</Badge>
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
