export type ServiceDue = {
  status: "unknown" | "ok" | "due_soon" | "overdue";
  next_km: number | null;
  next_date: string | null;
  km_left?: number | null;
  days_left?: number | null;
};

export type Vehicle = {
  id: number;
  registration_no: string;
  make: string;
  model: string;
  year: number | null;
  color: string;
  category: string;
  transmission: string;
  fuel_type: string;
  seats: number;
  has_ac: boolean;
  ownership: "owned" | "partner";
  daily_rate_cents: number;
  km_limit_per_day: number | null;
  extra_km_rate_cents: number;
  driver_option: string;
  daily_rate_with_driver_cents: number;
  deposit_cents: number;
  status: "active" | "maintenance" | "inactive";
  current_odometer_km: number;
  service_interval_km: number;
  service_interval_days: number;
  description_en?: string;
  description_si?: string;
  show_on_website: boolean;
  photos: { id: number; image: string; sort_order: number }[];
  compliance_problems: string[];
  service_due: ServiceDue;
  current_agreement: {
    id: number;
    owner_name: string;
    payout_type: string;
    owner_percent: string | null;
    monthly_amount_cents: number | null;
    end_date: string | null;
  } | null;
};

export type VehicleDocument = {
  id: number;
  vehicle: number;
  vehicle_registration: string;
  doc_type: string;
  reference_no: string;
  provider: string;
  issued_on: string | null;
  expires_on: string | null;
  notes: string;
  file_url: string | null;
  status: "valid" | "expiring" | "expired";
  days_left: number | null;
};

export type ServiceRecord = {
  id: number;
  vehicle: number;
  service_type: string;
  service_date: string;
  odometer_km: number;
  description: string;
  garage: string;
  cost_cents: number;
  next_service_km: number | null;
  next_service_date: string | null;
  invoice_url: string | null;
};

export type OdometerReading = {
  id: number;
  reading_km: number;
  recorded_at: string;
  source: string;
  note: string;
  recorded_by_name: string | null;
};

export type PartnerOwner = {
  id: number;
  name: string;
  phone: string;
  email: string;
  nic: string;
  address: string;
  bank_name: string;
  bank_branch: string;
  bank_account_name: string;
  bank_account_no: string;
  notes: string;
  is_active: boolean;
  vehicle_count: number;
};

export type Agreement = {
  id: number;
  vehicle: number;
  owner: number;
  owner_name: string;
  vehicle_registration: string;
  payout_type: "percent" | "fixed_per_hire" | "fixed_monthly";
  owner_percent: string | null;
  hire_amount_cents: number | null;
  monthly_amount_cents: number | null;
  start_date: string;
  end_date: string | null;
  notes: string;
  document_url: string | null;
};
