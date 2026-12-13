"use client";

import { VehicleForm } from "@/components/admin/fleet/vehicle-form";
import { PageHeader } from "@/components/admin/ui";
import { useAdmin } from "@/lib/admin/context";

export default function NewVehiclePage() {
  const { t } = useAdmin();
  return (
    <>
      <PageHeader title={t.fleet.addVehicle} />
      <VehicleForm />
    </>
  );
}
