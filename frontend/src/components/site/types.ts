export type CustomerPayment = {
  id: number;
  kind: string;
  kind_display: string;
  method: string;
  method_display: string;
  status: string;
  status_display: string;
  amount_cents: number;
  created_at: string;
};

export type CustomerBooking = {
  reference: string;
  status: string;
  status_display: string;
  vehicle: { id: number; make: string; model: string; year: number | null; photo: string | null };
  with_driver: boolean;
  driver: { name: string; phone: string } | null;
  start_at: string;
  end_at: string;
  pickup_location: string;
  days: number;
  rental_cents: number;
  driver_cents: number;
  total_cents: number;
  advance_due_cents: number;
  deposit_cents: number;
  included_km: number | null;
  extra_km_rate_cents: number;
  extra_km_cents: number;
  extra_charges_cents: number;
  discount_cents: number;
  grand_total_cents: number;
  paid_cents: number;
  balance_cents: number;
  refund_due_cents: number;
  hold_until: string | null;
  /** Unpaid website draft: when it expires. */
  draft_expires_at: string | null;
  /** The customer asked to cancel a paid booking; staff will finish it. */
  cancel_requested_at: string | null;
  payments: CustomerPayment[];
  can_pay: boolean;
  can_edit: boolean;
  can_cancel: boolean;
  review: { rating: number; comment: string; reply: string } | null;
  can_review: boolean;
  created_at: string;
};

export const STATUS_TONE: Record<string, "green" | "amber" | "red" | "zinc" | "blue"> = {
  draft: "zinc",
  pending_payment: "amber",
  payment_review: "amber",
  pending_approval: "blue",
  confirmed: "green",
  ongoing: "blue",
  completed: "zinc",
  cancelled: "red",
  expired: "zinc",
};
