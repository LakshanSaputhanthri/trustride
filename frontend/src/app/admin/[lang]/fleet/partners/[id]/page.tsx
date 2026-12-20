"use client";

import { useParams } from "next/navigation";

import { PartnerDetail } from "@/components/admin/fleet/partner-detail";

export default function PartnerPage() {
  const { id } = useParams<{ id: string }>();
  return <PartnerDetail key={id} id={id} />;
}
