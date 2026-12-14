"use client";

import Link from "next/link";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatLKR } from "@/lib/format";

import { Alert, Badge, Empty, LinkButton, Loading, PageHeader, Table, Td } from "../ui";
import { PayrollTabs } from "./tabs";
import type { PayProfile } from "./types";

export function PayPeople() {
  const { t, href } = useAdmin();
  const p = t.payroll;
  const { data, error } = useResource<PayProfile[]>("/payroll/profiles/");
  const rate = (c: number) => (c ? formatLKR(c) : "-");
  return (
    <>
      <PageHeader title={p.title} actions={<LinkButton href={href("/payroll/people/new")}>{p.addPerson}</LinkButton>} />
      <PayrollTabs />
      {error ? <Alert>{t.auth.genericError}</Alert> : null}
      {!data ? (
        <Loading />
      ) : data.length === 0 ? (
        <Empty>{p.noPeople}</Empty>
      ) : (
        <Table head={[p.cols.name, p.cols.designation, p.cols.salary, p.cols.trip, p.cols.day, p.cols.epf, ""]}>
          {data.map((x) => (
            <tr key={x.id}>
              <Td>
                <Link href={href(`/payroll/people/${x.id}`)} className="font-medium underline">
                  {x.name}
                </Link>
                <span className="block text-xs text-zinc-500">{x.phone}</span>
              </Td>
              <Td>{x.designation || "-"}</Td>
              <Td>{rate(x.basic_salary_cents)}</Td>
              <Td>{rate(x.trip_rate_cents)}</Td>
              <Td>{rate(x.day_rate_cents)}</Td>
              <Td>{x.epf_etf ? "✓" : ""}</Td>
              <Td>{!x.is_active && <Badge tone="zinc">{t.drivers.inactive}</Badge>}</Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}
