"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { localInputToIso } from "@/lib/format";

import type { Vehicle } from "../fleet/types";
import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, PageHeader, Select, Textarea } from "../ui";
import type { AdminBooking } from "./types";

export function NewBooking() {
  const { t, request, href } = useAdmin();
  const b = t.bookings;
  const router = useRouter();
  const { data: vehicles } = useResource<Page<Vehicle>>("/fleet/vehicles/?page_size=200&status=active");
  const [f, setF] = useState({
    customer_phone: "",
    customer_name: "",
    customer_email: "",
    vehicle: "",
    start: "",
    end: "",
    with_driver: false,
    pickup_location: "",
    internal_note: "",
  });
  const [errors, setErrors] = useState<{ fields: Record<string, string>; general: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const vehicle = vehicles?.results.find((v) => String(v.id) === f.vehicle);
  const set = (k: keyof typeof f) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement>) =>
    setF({ ...f, [k]: e.target.value });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors(null);
    try {
      const res = await request<AdminBooking>("/bookings/", {
        body: {
          customer_phone: f.customer_phone,
          customer_name: f.customer_name,
          customer_email: f.customer_email,
          vehicle: f.vehicle,
          start_at: localInputToIso(f.start),
          end_at: localInputToIso(f.end),
          with_driver: vehicle?.driver_option === "required" || f.with_driver,
          pickup_location: f.pickup_location,
          internal_note: f.internal_note,
        },
      });
      router.push(href(`/bookings/${res.id}`));
    } catch (err) {
      setErrors(apiErrors(err, t.auth.genericError));
      setBusy(false);
    }
  }

  const err = errors?.fields ?? {};
  return (
    <>
      <PageHeader title={b.newBooking} />
      <form onSubmit={submit} className="flex max-w-2xl flex-col gap-4">
        {errors?.general && <Alert>{errors.general}</Alert>}
        <Card title={b.customer}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label={b.customerPhone} error={err.customer_phone}>
              <Input required value={f.customer_phone} onChange={set("customer_phone")} placeholder="07X XXX XXXX" />
            </Field>
            <Field label={b.customerName} error={err.customer_name}>
              <Input value={f.customer_name} onChange={set("customer_name")} />
            </Field>
            <Field label={b.customerEmail} error={err.customer_email}>
              <Input type="email" value={f.customer_email} onChange={set("customer_email")} />
            </Field>
          </div>
        </Card>
        <Card title={b.trip}>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label={b.vehicle} error={err.vehicle}>
              <Select
                required
                value={f.vehicle}
                onChange={set("vehicle")}
                placeholder="—"
                options={(vehicles?.results ?? []).map((v): [string, string] => [String(v.id), `${v.registration_no} · ${v.make} ${v.model}`])}
              />
            </Field>
            <div className="flex items-end pb-2">
              {vehicle?.driver_option === "optional" && (
                <Checkbox label={t.booking.withDriver} checked={f.with_driver} onChange={(e) => setF({ ...f, with_driver: e.target.checked })} />
              )}
              {vehicle?.driver_option === "required" && <span className="text-sm text-zinc-600">{t.booking.driverRequired}</span>}
            </div>
            <Field label={t.booking.pickup} error={err.start_at}>
              <Input required type="datetime-local" value={f.start} onChange={set("start")} />
            </Field>
            <Field label={t.booking.return} error={err.end_at ?? err.with_driver}>
              <Input required type="datetime-local" value={f.end} min={f.start} onChange={set("end")} />
            </Field>
            <Field label={t.booking.pickupLocation}>
              <Input value={f.pickup_location} onChange={set("pickup_location")} />
            </Field>
          </div>
          <div className="mt-3">
            <Field label={b.internalNote}>
              <Textarea rows={2} value={f.internal_note} onChange={set("internal_note")} />
            </Field>
          </div>
        </Card>
        <div>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </div>
      </form>
    </>
  );
}
