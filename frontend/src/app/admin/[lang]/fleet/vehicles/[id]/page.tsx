"use client";

import { useParams } from "next/navigation";

import { VehicleDetail } from "@/components/admin/fleet/vehicle-detail";

export default function VehiclePage() {
  const { id } = useParams<{ id: string }>();
  return <VehicleDetail key={id} id={id} />;
}
