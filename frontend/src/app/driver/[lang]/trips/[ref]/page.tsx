"use client";

import { useParams } from "next/navigation";

import { TripDetail } from "@/components/driver/trip-detail";

export default function Page() {
  const { ref } = useParams<{ ref: string }>();
  return <TripDetail key={ref} reference={ref} />;
}
