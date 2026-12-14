"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";

import { Alert, apiErrors, Button, Card, Field, Input, Loading, PageHeader } from "../ui";
import { PayrollTabs } from "./tabs";

type Settings = { epf_employee_rate: string; epf_employer_rate: string; etf_rate: string; no_pay_divisor: number; employer_epf_no: string };

export function PayrollSettingsPage() {
  const { t } = useAdmin();
  const { data, reload } = useResource<Settings>("/payroll/settings/");
  return (
    <>
      <PageHeader title={t.payroll.title} />
      <PayrollTabs />
      {data ? <SettingsForm key={JSON.stringify(data)} initial={data} onSaved={reload} /> : <Loading />}
    </>
  );
}

function SettingsForm({ initial, onSaved }: { initial: Settings; onSaved: () => void }) {
  const { t, request } = useAdmin();
  const p = t.payroll;
  const [f, setF] = useState<Record<string, string>>(Object.fromEntries(Object.entries(initial).map(([k, v]) => [k, String(v)])));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    setGeneral(null);
    setSaved(false);
    try {
      await request("/payroll/settings/", { method: "PATCH", body: f });
      setSaved(true);
      onSaved();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setErrors(r.fields);
      setGeneral(r.general);
    }
  }

  const keys = ["epf_employee_rate", "epf_employer_rate", "etf_rate", "no_pay_divisor", "employer_epf_no"] as const;
  return (
    <form onSubmit={save} className="max-w-2xl">
      <Card title={p.settingsTitle}>
        {general && <Alert>{general}</Alert>}
        {saved && <Alert tone="green">{p.saved}</Alert>}
        <div className="grid gap-3 sm:grid-cols-3">
          {keys.map((k) => (
            <Field key={k} label={p.settings[k]} error={errors[k]} hint={k === "no_pay_divisor" ? p.divisorHint : undefined}>
              <Input
                type={k === "employer_epf_no" ? "text" : "number"}
                step={k === "no_pay_divisor" ? 1 : "0.01"}
                value={f[k]}
                onChange={(e) => setF({ ...f, [k]: e.target.value })}
              />
            </Field>
          ))}
        </div>
        <div className="mt-4">
          <Button type="submit">{t.ui.save}</Button>
        </div>
      </Card>
    </form>
  );
}
