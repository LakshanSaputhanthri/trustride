"use client";

import { useParams } from "next/navigation";

import { MyPayslip } from "@/components/payroll/my-payslips";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <MyPayslip key={id} id={id} />;
}
