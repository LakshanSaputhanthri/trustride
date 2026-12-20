"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { ApiError, type Page } from "@/lib/api";
import { useResource } from "@/lib/admin/use-resource";
import { centsToRupees, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, Modal, Select, Textarea } from "../ui";
import { PORTION_FIELD, PortionFields, type PayoutType } from "./partner-portion";
import { PartnerForm } from "./partners";
import { PhotoPicker } from "./photo-picker";
import type { PartnerOwner, Vehicle } from "./types";

type FormState = Record<string, string | boolean>;

const ADD_NEW = "__new__";

function initial(v?: Vehicle): FormState {
  return {
    registration_no: v?.registration_no ?? "",
    make: v?.make ?? "",
    model: v?.model ?? "",
    year: v?.year?.toString() ?? "",
    color: v?.color ?? "",
    category: v?.category ?? "car",
    transmission: v?.transmission ?? "auto",
    fuel_type: v?.fuel_type ?? "petrol",
    seats: v?.seats?.toString() ?? "4",
    has_ac: v?.has_ac ?? true,
    ownership: v?.ownership ?? "owned",
    daily_rate: centsToRupees(v?.daily_rate_cents),
    km_limit_per_day: v?.km_limit_per_day?.toString() ?? "",
    extra_km_rate: centsToRupees(v?.extra_km_rate_cents ?? 0),
    driver_option: v?.driver_option ?? "optional",
    daily_rate_with_driver: centsToRupees(v?.daily_rate_with_driver_cents ?? 0),
    deposit: centsToRupees(v?.deposit_cents ?? 0),
    status: v?.status ?? "active",
    current_odometer_km: v?.current_odometer_km?.toString() ?? "",
    service_interval_km: v?.service_interval_km?.toString() ?? "5000",
    service_interval_days: v?.service_interval_days?.toString() ?? "180",
    description_en: v?.description_en ?? "",
    description_si: v?.description_si ?? "",
    show_on_website: v?.show_on_website ?? true,
  };
}

const int = (s: string | boolean) => (s === "" ? null : Number(s));

export function VehicleForm({ vehicle, onSaved }: { vehicle?: Vehicle; onSaved?: (v: Vehicle) => void }) {
  const { t, request, href, isAdmin } = useAdmin();
  const router = useRouter();
  const f = t.fleet.fields;
  const c = t.fleet.choices;
  const [form, setForm] = useState<FormState>(() => initial(vehicle));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const set = (key: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setForm((s) => ({ ...s, [key]: e.target.type === "checkbox" ? (e.target as HTMLInputElement).checked : e.target.value }));
  const str = (key: string) => String(form[key] ?? "");

  // Partner-owned vehicle being added: link it to its owner and set their portion now.
  const askPartner = !vehicle && form.ownership === "partner" && isAdmin;
  const owners = useResource<Page<PartnerOwner>>(askPartner ? "/fleet/partners/?is_active=true&page_size=200" : null);
  const [partner, setPartner] = useState("");
  const [addingPartner, setAddingPartner] = useState(false);
  const [photos, setPhotos] = useState<File[]>([]);
  // A partner just added in the popup is shown at once, before the list reloads.
  const [added, setAdded] = useState<PartnerOwner | null>(null);
  const ownerList = [
    ...(owners.data?.results ?? []),
    ...(added && !owners.data?.results.some((o) => o.id === added.id) ? [added] : []),
  ];
  const [payout, setPayout] = useState<PayoutType>("percent");
  const [portion, setPortion] = useState("");
  const [since, setSince] = useState(() => new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Colombo" }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors({});
    setGeneral(null);
    const body: Record<string, unknown> = {
      registration_no: form.registration_no,
      make: form.make,
      model: form.model,
      year: int(form.year),
      color: form.color,
      category: form.category,
      transmission: form.transmission,
      fuel_type: form.fuel_type,
      seats: int(form.seats),
      has_ac: form.has_ac,
      ownership: form.ownership,
      daily_rate_cents: rupeesToCents(str("daily_rate")) ?? 0,
      km_limit_per_day: int(form.km_limit_per_day),
      extra_km_rate_cents: rupeesToCents(str("extra_km_rate")) ?? 0,
      driver_option: form.driver_option,
      daily_rate_with_driver_cents: rupeesToCents(str("daily_rate_with_driver")) ?? 0,
      deposit_cents: rupeesToCents(str("deposit")) ?? 0,
      status: form.status,
      service_interval_km: int(form.service_interval_km),
      service_interval_days: int(form.service_interval_days),
      description_en: form.description_en,
      description_si: form.description_si,
      show_on_website: form.show_on_website,
    };
    if (!vehicle) body.current_odometer_km = int(form.current_odometer_km) ?? 0;
    try {
      if (askPartner) {
        const ownerId = partner;
        if (ownerId) {
          body.agreement = {
            owner: Number(ownerId),
            payout_type: payout,
            [PORTION_FIELD[payout]]: payout === "percent" ? portion : rupeesToCents(portion),
            start_date: since,
          };
        }
      }
      const saved = vehicle
        ? await request<Vehicle>(`/fleet/vehicles/${vehicle.id}/`, { method: "PATCH", body })
        : await request<Vehicle>("/fleet/vehicles/", { body });
      // New vehicle: upload the chosen photos one by one, in order (first = cover).
      let photoFailed = false;
      for (const [i, file] of (vehicle ? [] : photos).entries()) {
        const fd = new FormData();
        fd.set("image", file);
        fd.set("sort_order", String(i));
        try {
          await request(`/fleet/vehicles/${saved.id}/photos/`, { body: fd });
        } catch {
          photoFailed = true;
        }
      }
      if (onSaved) onSaved(saved);
      else router.push(href(`/fleet/vehicles/${saved.id}${photoFailed ? "?tab=photos&photos=failed" : ""}`));
    } catch (err) {
      const { fields, general } = apiErrors(err, t.auth.genericError);
      // Map API money fields back to the rupee inputs
      const rename: Record<string, string> = {
        daily_rate_cents: "daily_rate",
        extra_km_rate_cents: "extra_km_rate",
        daily_rate_with_driver_cents: "daily_rate_with_driver",
        deposit_cents: "deposit",
      };
      const mapped = Object.fromEntries(Object.entries(fields).map(([k, v]) => [rename[k] ?? k, v]));
      // Errors in the partner terms come back nested under "agreement".
      const nested = err instanceof ApiError ? (err.data as Record<string, unknown> | null)?.agreement : null;
      if (nested && typeof nested === "object" && !Array.isArray(nested)) {
        const n = nested as Record<string, string[]>;
        mapped.partner = n.owner?.[0];
        mapped.portion = n[PORTION_FIELD[payout]]?.[0];
        mapped.since = n.start_date?.[0];
      }
      setErrors(mapped);
      setGeneral(general);
    } finally {
      setBusy(false);
    }
  }

  const grid = "grid gap-4 sm:grid-cols-2 lg:grid-cols-3";
  return (
    <form onSubmit={submit} className="flex flex-col gap-5">
      {general && <Alert>{general}</Alert>}
      <Card>
        <div className={grid}>
          <Field label={f.registration_no} error={errors.registration_no}>
            <Input value={str("registration_no")} onChange={set("registration_no")} placeholder="WP CAB-1234" required />
          </Field>
          <Field label={f.make} error={errors.make}>
            <Input value={str("make")} onChange={set("make")} placeholder="Toyota" required />
          </Field>
          <Field label={f.model} error={errors.model}>
            <Input value={str("model")} onChange={set("model")} placeholder="Axio" required />
          </Field>
          <Field label={f.year} error={errors.year}>
            <Input type="number" value={str("year")} onChange={set("year")} min={1950} max={2100} />
          </Field>
          <Field label={f.color} error={errors.color}>
            <Input value={str("color")} onChange={set("color")} />
          </Field>
          <Field label={f.category}>
            <Select value={str("category")} onChange={set("category")} options={c.category} />
          </Field>
          <Field label={f.transmission}>
            <Select value={str("transmission")} onChange={set("transmission")} options={c.transmission} />
          </Field>
          <Field label={f.fuel_type}>
            <Select value={str("fuel_type")} onChange={set("fuel_type")} options={c.fuel_type} />
          </Field>
          <Field label={f.seats} error={errors.seats}>
            <Input type="number" min={1} value={str("seats")} onChange={set("seats")} required />
          </Field>
          <Field label={f.ownership}>
            <Select value={str("ownership")} onChange={set("ownership")} options={c.ownership} />
          </Field>
          <Field label={f.status}>
            <Select value={str("status")} onChange={set("status")} options={c.status} />
          </Field>
          {!vehicle && (
            <Field label={f.initial_odometer} error={errors.current_odometer_km}>
              <Input type="number" min={0} value={str("current_odometer_km")} onChange={set("current_odometer_km")} />
            </Field>
          )}
        </div>
        <div className="mt-4 flex gap-6">
          <Checkbox label={f.has_ac} checked={Boolean(form.has_ac)} onChange={set("has_ac")} />
          <Checkbox label={f.show_on_website} checked={Boolean(form.show_on_website)} onChange={set("show_on_website")} />
        </div>
      </Card>

      {!vehicle && form.ownership === "partner" && (
        <Card title={t.fleet.agreement.partnerCard}>
          {!isAdmin ? (
            <p className="text-sm text-zinc-500">{t.fleet.agreement.adminOnly}</p>
          ) : (
            <>
              <p className="mb-3 text-sm text-zinc-500">{t.fleet.agreement.partnerHint}</p>
              <div className={grid}>
                <Field label={t.fleet.fields.owner} error={errors.partner}>
                  <Select
                    value={partner}
                    onChange={(e) => (e.target.value === ADD_NEW ? setAddingPartner(true) : setPartner(e.target.value))}
                    options={[
                      ...ownerList.map((o) => [String(o.id), `${o.name} · ${o.phone}`] as [string, string]),
                      [ADD_NEW, `+ ${t.fleet.partner.add}…`],
                    ]}
                    placeholder={owners.data && ownerList.length === 0 ? t.fleet.agreement.noPartners : t.fleet.agreement.later}
                  />
                </Field>
                <div className="flex items-end">
                  <Button tone="secondary" onClick={() => setAddingPartner(true)}>
                    + {t.fleet.partner.add}
                  </Button>
                </div>
              </div>
              {addingPartner && (
                <Modal title={t.fleet.partner.add} onClose={() => setAddingPartner(false)}>
                  <PartnerForm
                    bare
                    onDone={(saved, created) => {
                      setAddingPartner(false);
                      if (saved && created) {
                        setAdded(created);
                        setPartner(String(created.id));
                        owners.reload();
                      }
                    }}
                  />
                </Modal>
              )}
              {partner && (
                <div className={`${grid} mt-4`}>
                  <PortionFields payout={payout} amount={portion} onPayout={setPayout} onAmount={setPortion} error={errors.portion} />
                  <Field label={t.fleet.agreement.start_date} error={errors.since}>
                    <Input type="date" value={since} onChange={(e) => setSince(e.target.value)} required />
                  </Field>
                </div>
              )}
            </>
          )}
        </Card>
      )}

      <Card>
        <div className={grid}>
          <Field label={f.driver_option}>
            <Select value={str("driver_option")} onChange={set("driver_option")} options={c.driver_option} />
          </Field>
          {form.driver_option !== "required" && (
            <Field label={f.daily_rate} error={errors.daily_rate}>
              <Input type="number" min={0} step="0.01" value={str("daily_rate")} onChange={set("daily_rate")} required />
            </Field>
          )}
          {form.driver_option !== "self_drive" && (
            <Field label={f.daily_rate_with_driver} error={errors.daily_rate_with_driver}>
              <Input
                type="number"
                min={0}
                step="0.01"
                value={str("daily_rate_with_driver")}
                onChange={set("daily_rate_with_driver")}
                required
              />
            </Field>
          )}
          <Field label={f.km_limit_per_day} hint={f.km_limit_hint} error={errors.km_limit_per_day}>
            <Input type="number" min={0} value={str("km_limit_per_day")} onChange={set("km_limit_per_day")} />
          </Field>
          <Field label={f.extra_km_rate} error={errors.extra_km_rate}>
            <Input type="number" min={0} step="0.01" value={str("extra_km_rate")} onChange={set("extra_km_rate")} />
          </Field>
          <Field label={f.deposit} error={errors.deposit}>
            <Input type="number" min={0} step="0.01" value={str("deposit")} onChange={set("deposit")} />
          </Field>
          <Field label={f.service_interval_km} error={errors.service_interval_km}>
            <Input type="number" min={1} value={str("service_interval_km")} onChange={set("service_interval_km")} />
          </Field>
          <Field label={f.service_interval_days} error={errors.service_interval_days}>
            <Input type="number" min={1} value={str("service_interval_days")} onChange={set("service_interval_days")} />
          </Field>
        </div>
      </Card>

      <Card>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={f.description_en}>
            <Textarea value={str("description_en")} onChange={set("description_en")} />
          </Field>
          <Field label={f.description_si}>
            <Textarea lang="si" value={str("description_si")} onChange={set("description_si")} />
          </Field>
        </div>
      </Card>

      {!vehicle && (
        <Card title={t.fleet.tabs.photos}>
          <PhotoPicker files={photos} onChange={setPhotos} />
        </Card>
      )}

      <div className="flex justify-end gap-2">
        <Button tone="secondary" onClick={() => router.back()}>
          {t.ui.cancel}
        </Button>
        <Button type="submit" disabled={busy}>
          {t.ui.save}
        </Button>
      </div>
    </form>
  );
}
