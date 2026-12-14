"use client";

import Link from "next/link";

import { Alert, Badge, Button, Empty, Loading, PageHeader } from "@/components/admin/ui";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatLKR, formatMonth } from "@/lib/format";

import { PayslipDocument } from "./payslip-document";
import type { Payslip } from "./types";

/** The signed-in person's own payslips (admin portal and driver portal). */
export function MyPayslips() {
  const { t, href, lang } = useAdmin();
  const p = t.payroll;
  const { data, error } = useResource<Payslip[]>("/my/payslips/");
  return (
    <div className="flex flex-col gap-4">
      <PageHeader title={p.myPayslips} />
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {!data ? (
        <Loading />
      ) : data.length === 0 ? (
        <Empty>{p.noPayslips}</Empty>
      ) : (
        <ul className="flex flex-col gap-2">
          {data.map((s) => (
            <li key={s.id}>
              <Link href={href(`/payslips/${s.id}`)} className="flex items-center justify-between rounded-xl border border-zinc-200 bg-white p-4">
                <span className="font-medium">{formatMonth(s.period.year, s.period.month, lang)}</span>
                <span className="flex items-center gap-2">
                  <span className="font-semibold tabular-nums">{formatLKR(s.net_cents)}</span>
                  <Badge tone={s.paid_at ? "green" : "zinc"}>{s.paid_at ? p.paid : p.unpaid}</Badge>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function MyPayslip({ id }: { id: string }) {
  const { t, href } = useAdmin();
  const { data, error } = useResource<Payslip>(`/my/payslips/${id}/`);
  if (error && !data) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between print:hidden">
        <Link href={href("/payslips")} className="text-sm text-zinc-500">
          ← {t.payroll.myPayslips}
        </Link>
        <Button tone="secondary" onClick={() => window.print()}>
          {t.payroll.print}
        </Button>
      </div>
      <PayslipDocument slip={data} />
    </div>
  );
}
