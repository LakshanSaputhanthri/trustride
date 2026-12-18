/** The daily prices a vehicle is offered at: without a driver, with one, or both. */
export function vehiclePrices(
  v: { driver_option: string; daily_rate_cents: number; daily_rate_with_driver_cents: number },
  t: { withoutDriver: string; withDriver: string },
): { label: string; cents: number }[] {
  const prices = [];
  if (v.driver_option !== "required") prices.push({ label: t.withoutDriver, cents: v.daily_rate_cents });
  if (v.driver_option !== "self_drive") prices.push({ label: t.withDriver, cents: v.daily_rate_with_driver_cents });
  return prices;
}
