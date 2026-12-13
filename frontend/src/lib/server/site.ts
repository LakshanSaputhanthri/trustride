import { cache } from "react";

import { api, ApiError, type Page, type PublicSite, type PublicVehicle } from "@/lib/api";

/** Website content for a company, or null if unknown/suspended. Memoised per request. */
export const getSite = cache(async (tenant: string): Promise<PublicSite | null> => {
  try {
    return await api<PublicSite>("/public/site/", { tenant });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
});

export async function getVehicles(tenant: string): Promise<PublicVehicle[]> {
  const page = await api<Page<PublicVehicle>>("/public/vehicles/?page_size=200", { tenant });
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
