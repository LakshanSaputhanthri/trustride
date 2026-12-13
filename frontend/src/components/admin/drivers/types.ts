export type Driver = {
  id: number;
  user_id: number;
  phone: string;
  full_name: string;
  is_active: boolean;
  nic_no: string;
  licence_no: string;
  licence_classes: string;
  licence_expires_on: string | null;
  address: string;
  emergency_contact_name: string;
  emergency_contact_phone: string;
  employment_type: "employee" | "freelance";
  joined_on: string | null;
  notes: string;
  licence_url: string | null;
  licence_status: "ok" | "expiring" | "expired" | "missing";
  licence_days_left: number | null;
  upcoming_trips: number;
  created_at: string;
};

export type Leave = { id: number; driver: number; driver_name: string; start_date: string; end_date: string; reason: string };
