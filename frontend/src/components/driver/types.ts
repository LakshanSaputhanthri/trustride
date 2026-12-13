export type DriverTrip = {
  reference: string;
  status: "confirmed" | "ongoing" | "completed";
  status_display: string;
  vehicle: { registration_no: string; make: string; model: string; odometer_km: number };
  customer: { name: string; phone?: string };
  start_at: string;
  end_at: string;
  days: number;
  pickup_location: string;
  dropoff_location: string;
  customer_note: string;
  included_km: number | null;
  start_odometer_km: number | null;
  end_odometer_km: number | null;
  balance_cents: number;
  can_start: boolean;
  can_complete: boolean;
};

export type DriverMe = {
  name: string;
  phone: string;
  licence_no: string;
  licence_classes: string;
  licence_expires_on: string | null;
  licence_status: "ok" | "expiring" | "expired" | "missing";
  licence_days_left: number | null;
  trips_today: number;
};

export type OwnLeave = { id: number; start_date: string; end_date: string; reason: string };
