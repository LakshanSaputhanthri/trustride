import { cache } from "react";

import { api, ApiError, type Page, type PublicReviews, type PublicSite, type PublicVehicle } from "@/lib/api";

/** Website content for a company, or null if unknown/suspended. Memoised per request. */
export const getSite = cache(async (tenant: string): Promise<PublicSite | null> => {
  try {
    return await api<PublicSite>("/public/site/", { tenant });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
});

export type VehicleSearch = { start?: string; end?: string; driver?: string };

/** Website vehicles; with start and end (ISO), only those free for the whole period. */
export async function getVehicles(tenant: string, search: VehicleSearch = {}): Promise<PublicVehicle[]> {
  const q = new URLSearchParams({ page_size: "200" });
  for (const [k, v] of Object.entries(search)) if (v) q.set(k, v);
  const page = await api<Page<PublicVehicle>>(`/public/vehicles/?${q}`, { tenant });
  return page.results;
}

export async function getVehicle(tenant: string, id: string): Promise<PublicVehicle | null> {
  if (!/^\d+$/.test(id)) return null;
  try {
    return await api<PublicVehicle>(`/public/vehicles/${id}/`, { tenant });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}

/** Published (4-5 star) reviews for the website. Optional: a failure shows no reviews, not an error page. */
export async function getReviews(tenant: string): Promise<PublicReviews> {
  try {
    return await api<PublicReviews>("/public/reviews/", { tenant });
  } catch (err) {
    console.error("reviews unavailable", err);
    return { average: null, count: 0, results: [] };
  }
}
