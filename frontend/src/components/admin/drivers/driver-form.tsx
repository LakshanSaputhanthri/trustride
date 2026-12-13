"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";

import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, PageHeader, Select, Textarea } from "../ui";
import type { Driver } from "./types";

const TEXT = [
  "nic_no", "licence_no", "licence_classes", "emergency_contact_name", "emergency_contact_phone",
] as const;

type Form = Record<string, string | boolean>;

function toForm(d?: Driver): Form {
  return {
    phone: d?.phone ?? "",
    full_name: d?.full_name ?? "",
    is_active: d?.is_active ?? true,
    nic_no: d?.nic_no ?? "",
    licence_no: d?.licence_no ?? "",
    licence_classes: d?.licence_classes ?? "",
    licence_expires_on: d?.licence_expires_on ?? "",
    address: d?.address ?? "",
    emergency_contact_name: d?.emergency_contact_name ?? "",
    emergency_contact_phone: d?.emergency_contact_phone ?? "",
    employment_type: d?.employment_type ?? "employee",
    joined_on: d?.joined_on ?? "",
    notes: d?.notes ?? "",
  };
}

/** Create (no driver) or edit a driver. */
export function DriverForm({ driver, onSaved }: { driver?: Driver; onSaved?: (d: Driver) => void }) {
  const { t, request, href, isAdmin } = useAdmin();
  const dr = t.drivers;
  const fl = dr.fields;
  const router = useRouter();
  const [f, setF] = useState<Form>(toForm(driver));
  const [errors, setErrors] = useState<{ fields: Record<string, string>; general: string | null } | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const readOnly = !isAdmin;
  const err = errors?.fields ?? {};
  const bind = (k: string) => ({
    value: String(f[k] ?? ""),
    disabled: readOnly,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => {
      setF({ ...f, [k]: e.target.value });
      setSaved(false);
    },
  });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors(null);
    const body: Form = { ...f };
    for (const k of ["licence_expires_on", "joined_on"]) if (body[k] === "") body[k] = null as never;
    try {
      if (driver) {
        delete body.phone;
        const res = await request<Driver>(`/drivers/${driver.id}/`, { method: "PATCH", body });
        setSaved(true);
        onSaved?.(res);
      } else {
        const res = await request<Driver>("/drivers/", { body });
        router.push(href(`/drivers/${res.id}`));
      }
    } catch (error) {
      setErrors(apiErrors(error, t.auth.genericError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      {errors?.general && <Alert>{errors.general}</Alert>}
      {saved && <Alert tone="green">{dr.saved}</Alert>}
      <Card>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={fl.phone} hint={driver ? undefined : dr.phoneHint} error={err.phone}>
            <Input required placeholder="07X XXX XXXX" {...bind("phone")} disabled={readOnly || Boolean(driver)} />
          </Field>
          <Field label={fl.full_name} error={err.full_name}>
            <Input required {...bind("full_name")} />
          </Field>
          {TEXT.map((k) => (
            <Field key={k} label={fl[k]} error={err[k]}>
              <Input {...bind(k)} />
            </Field>
          ))}
          <Field label={fl.licence_expires_on} error={err.licence_expires_on}>
            <Input type="date" {...bind("licence_expires_on")} />
          </Field>
          <Field label={fl.employment_type}>
            <Select options={dr.employment} {...bind("employment_type")} />
          </Field>
          <Field label={fl.joined_on} error={err.joined_on}>
            <Input type="date" {...bind("joined_on")} />
          </Field>
          <Field label={fl.address}>
            <Textarea rows={2} {...bind("address")} />
          </Field>
          <Field label={fl.notes}>
            <Textarea rows={2} {...bind("notes")} />
          </Field>
        </div>
        {driver && (
          <div className="mt-3">
            <Checkbox label={fl.is_active} checked={Boolean(f.is_active)} disabled={readOnly} onChange={(e) => setF({ ...f, is_active: e.target.checked })} />
          </div>
        )}
      </Card>
      {!readOnly && (
        <div>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </div>
      )}
    </form>
  );
}

export function NewDriver() {
  const { t } = useAdmin();
  return (
    <>
      <PageHeader title={t.drivers.newTitle} />
      <div className="max-w-3xl">
        <DriverForm />
      </div>
    </>
  );
}
