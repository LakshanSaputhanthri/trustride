"use client";

import { useParams } from "next/navigation";

import { DriverDetail } from "@/components/admin/drivers/driver-detail";

export default function Page() {
  const { id } = useParams<{ id: string }>();
  return <DriverDetail key={id} id={id} />;
}
