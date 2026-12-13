"use client";

import { useParams } from "next/navigation";

import { BookingDetail } from "@/components/admin/bookings/booking-detail";

export default function BookingPage() {
  const { id } = useParams<{ id: string }>();
  return <BookingDetail key={id} id={id} />;
}
