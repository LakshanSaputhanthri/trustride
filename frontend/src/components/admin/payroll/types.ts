export type RunTotals = {
  count: number;
  paid_count: number;
  gross_cents: number;
  deductions_cents: number;
  net_cents: number;
  epf_employee_cents: number;
  epf_employer_cents: number;
  etf_cents: number;
  epf_total_cents: number;
};

export type PayrollRun = {
  id: number;
  year: number;
  month: number;
  status: "draft" | "finalized";
  finalized_at: string | null;
  totals: RunTotals;
};

export type Allowance = { id?: number; name: string; amount_cents: number; epf_applicable: boolean };

export type PayProfile = {
  id: number;
  user: number;
  name: string;
  phone: string;
  role: string | null;
  designation: string;
  basic_salary_cents: number;
  trip_rate_cents: number;
  day_rate_cents: number;
  epf_etf: boolean;
  epf_no: string;
  bank_name: string;
  bank_branch: string;
  account_name: string;
  account_no: string;
  is_active: boolean;
  notes: string;
  allowances: Allowance[];
};
