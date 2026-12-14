"use client";

import { useParams } from "next/navigation";

import { PayslipAdmin } from "@/components/admin/payroll/payslip-admin";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <PayslipAdmin key={id} id={id} />;
}
