"use client";

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { VehicleDetail } from "@/components/admin/fleet/vehicle-detail";

export default function VehiclePage() {
  const { id } = useParams<{ id: string }>();
  return (
    // VehicleDetail reads the query string (?tab=photos).
    <Suspense>
      <VehicleDetail key={id} id={id} />
    </Suspense>
  );
}
