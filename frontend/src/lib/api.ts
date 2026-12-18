/** Thin client for the Django API. The tenant (company slug) travels in the X-Tenant header. */

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public data: Record<string, unknown>,
  ) {
    super(typeof data?.detail === "string" ? data.detail : `API error ${status}`);
  }
}

type ApiOptions = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  tenant?: string;
  token?: string | null;
  locale?: string;
  cache?: RequestCache;
};

export async function api<T = unknown>(path: string, opts: ApiOptions = {}): Promise<T> {
  const isForm = typeof FormData !== "undefined" && opts.body instanceof FormData;
  const headers: Record<string, string> = { Accept: "application/json" };
  if (opts.body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (opts.tenant) headers["X-Tenant"] = opts.tenant;
  if (opts.token) headers["Authorization"] = `Bearer ${opts.token}`;
  if (opts.locale) headers["Accept-Language"] = opts.locale;

  const res = await fetch(`${API_URL}${path}`, {
    method: opts.method ?? (opts.body !== undefined ? "POST" : "GET"),
    headers,
    body: isForm ? (opts.body as FormData) : opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    cache: opts.cache ?? "no-store",
  });
  const data = res.status === 204 ? {} : await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(res.status, data);
  return data as T;
}

export type PublicCompany = {
  name: string;
  slug: string;
  phone: string;
  email: string;
  address: string;
  default_language: string;
};

export type SiteHighlight = {
  id: number;
  icon: string;
  title_en: string;
  title_si: string;
  text_en: string;
  text_si: string;
  sort_order: number;
};
export type SiteFaq = {
  id: number;
  question_en: string;
  question_si: string;
  answer_en: string;
  answer_si: string;
  sort_order: number;
};
export type SiteTemplate = "classic" | "split" | "minimal";
export type SiteTexts = {
  hero_title_en: string;
  hero_title_si: string;
  hero_subtitle_en: string;
  hero_subtitle_si: string;
  about_en: string;
  about_si: string;
  opening_hours_en: string;
  opening_hours_si: string;
  meta_description_en: string;
  meta_description_si: string;
};
export type PublicSite = SiteTexts & {
  company: PublicCompany;
  template: SiteTemplate;
  brand_color: string;
  logo_url: string | null;
  hero_image_url: string | null;
  whatsapp: string;
  facebook_url: string;
  instagram_url: string;
  map_url: string;
  highlights: SiteHighlight[];
  faqs: SiteFaq[];
};

export type Membership = { company_slug: string; company_name: string; role: string; suspended?: boolean };
export type Me = {
  id: number;
  phone: string;
  full_name: string;
  email: string;
  preferred_language: string;
  memberships: Membership[];
};

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

export type PublicVehicle = {
  id: number;
  make: string;
  model: string;
  year: number | null;
  category: string;
  transmission: string;
  fuel_type: string;
  seats: number;
  has_ac: boolean;
  daily_rate_cents: number;
  km_limit_per_day: number | null;
  extra_km_rate_cents: number;
  driver_option: "self_drive" | "optional" | "required";
  daily_rate_with_driver_cents: number;
  deposit_cents: number;
  description_en: string;
  description_si: string;
  photos: string[];
};

export type PublicBookingSettings = {
  advance_percent: number;
  min_advance_cents: number;
  payment_hold_minutes: number;
  bank_slip_hold_hours: number;
  free_cancellation_hours: number;
  min_lead_hours: number;
  bank_transfer_details: string;
  payhere_enabled: boolean;
};

export type PublicReview = { id: number; name: string; rating: number; comment: string; reply: string; vehicle: string; created_at: string };
export type PublicReviews = { average: number | null; count: number; results: PublicReview[] };
