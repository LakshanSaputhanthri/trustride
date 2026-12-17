"use client";

import { useParams } from "next/navigation";

import { InvoicePage } from "@/components/admin/billing/billing";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <InvoicePage key={id} id={id} />;
}
