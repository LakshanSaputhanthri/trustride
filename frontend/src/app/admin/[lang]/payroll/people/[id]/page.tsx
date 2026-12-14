"use client";

import { useParams } from "next/navigation";

import { PersonPage } from "@/components/admin/payroll/person-form";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <PersonPage key={id} id={id} />;
}
