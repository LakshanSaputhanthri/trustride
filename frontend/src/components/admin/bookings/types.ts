export type AdminPayment = {
  id: number;
  kind: string;
  kind_display: string;
  method: string;
  method_display: string;
  status: string;
  status_display: string;
  amount_cents: number;
  has_slip: boolean;
  slip_url: string | null;
  note: string;
  recorded_by_name: string | null;
  reviewed_by_name: string | null;
  reviewed_at: string | null;
  created_at: string;
};

export type AdminBooking = {
  id: number;
  reference: string;
  status: string;
  status_display: string;
  source: string;
  source_display: string;
  vehicle: { id: number; make: string; model: string; year: number | null };
  vehicle_registration: string;
  customer: { id: number; name: string; phone: string; email: string; nic_or_passport: string; driving_licence_no: string };
  with_driver: boolean;
  driver: number | null;
  driver_name: string | null;
  start_at: string;
  end_at: string;
  pickup_location: string;
  dropoff_location: string;
  customer_note: string;
  internal_note: string;
  days: number;
  daily_rate_cents: number;
  rental_cents: number;
  driver_cents: number;
  total_cents: number;
  advance_due_cents: number;
  deposit_cents: number;
  included_km: number | null;
  extra_km: number;
  extra_km_cents: number;
  extra_charges_cents: number;
  extra_charges_note: string;
  discount_cents: number;
  grand_total_cents: number;
  paid_cents: number;
  balance_cents: number;
  refund_due_cents: number;
  start_odometer_km: number | null;
  end_odometer_km: number | null;
  hold_until: string | null;
  needs_attention: boolean;
  attention_note: string;
  cancel_reason: string;
  cancel_requested_at: string | null;
  cancel_request_reason: string;
  customer_link: string;
  agreement_files: { id: number; name: string; url: string; uploaded_by_name: string | null; created_at: string }[];
  payments: AdminPayment[];
  created_at: string;
};

export type AdminBookingRow = Pick<
  AdminBooking,
  | "id"
  | "reference"
  | "status"
  | "status_display"
  | "vehicle_registration"
  | "with_driver"
  | "driver_name"
  | "start_at"
  | "end_at"
  | "total_cents"
  | "grand_total_cents"
  | "paid_cents"
  | "needs_attention"
  | "cancel_requested_at"
  | "source"
> & { customer: { name: string; phone: string } };

export type DriverOption = { id: number; name: string; phone: string; available: boolean | null; on_leave?: boolean };
