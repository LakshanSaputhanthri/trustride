import { api, ApiError, type PublicCompany } from "./api";

/** Public company info, or null if the slug is unknown or the company is suspended. */
export async function getCompany(tenant: string): Promise<PublicCompany | null> {
  try {
    return await api<PublicCompany>("/public/company/", { tenant });
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return null;
    throw err;
  }
}
