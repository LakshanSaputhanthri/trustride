"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { centsToRupees, rupeesToCents } from "@/lib/format";

import { Alert, apiErrors, Button, Card, Checkbox, Field, Input, Loading, PageHeader, Select, Textarea } from "../ui";
import type { PayProfile } from "./types";

type Candidate = { id: number; name: string; phone: string; role: string };
type AllowanceRow = { name: string; amount: string; epf_applicable: boolean };

const MONEY = ["basic_salary_cents", "trip_rate_cents", "day_rate_cents"] as const;
const TEXT = ["designation", "epf_no", "bank_name", "bank_branch", "account_name", "account_no"] as const;

export function PersonPage({ id }: { id?: string }) {
  const { t, href } = useAdmin();
  const existing = useResource<PayProfile>(id ? `/payroll/profiles/${id}/` : null);
  if (id && !existing.data) return existing.error ? <Alert>{t.auth.genericError}</Alert> : <Loading />;
  return (
    <>
      <PageHeader back={<Link href={href("/payroll/people")}>← {t.payroll.tabs.people}</Link>} title={existing.data?.name ?? t.payroll.addPerson} />
      <div className="max-w-3xl">
        <PersonForm key={existing.data ? JSON.stringify(existing.data) : "new"} profile={existing.data ?? undefined} onSaved={existing.reload} />
      </div>
    </>
  );
}

function PersonForm({ profile, onSaved }: { profile?: PayProfile; onSaved: () => void }) {
  const { t, request, href } = useAdmin();
  const p = t.payroll;
  const router = useRouter();
  const candidates = useResource<Candidate[]>(profile ? null : "/payroll/profiles/candidates/");
  const [user, setUser] = useState(profile ? String(profile.user) : "");
  const [f, setF] = useState<Record<string, string>>(() => {
    const out: Record<string, string> = { notes: profile?.notes ?? "" };
    for (const k of MONEY) out[k] = profile ? centsToRupees(profile[k]) : "0";
    for (const k of TEXT) out[k] = profile?.[k] ?? "";
    return out;
  });
  const [epf, setEpf] = useState(profile?.epf_etf ?? false);
  const [active, setActive] = useState(profile?.is_active ?? true);
  const [allowances, setAllowances] = useState<AllowanceRow[]>(
    (profile?.allowances ?? []).map((a) => ({ name: a.name, amount: centsToRupees(a.amount_cents), epf_applicable: a.epf_applicable })),
  );
  const [errors, setErrors] = useState<{ fields: Record<string, string>; general: string | null } | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const err = errors?.fields ?? {};
  const bind = (k: string) => ({ value: f[k], onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => setF({ ...f, [k]: e.target.value }) });

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors(null);
    setSaved(false);
    const body: Record<string, unknown> = { ...f, epf_etf: epf, is_active: active };
    for (const k of MONEY) body[k] = rupeesToCents(f[k]) ?? 0;
    body.allowances = allowances
      .filter((a) => a.name.trim())
      .map((a) => ({ name: a.name.trim(), amount_cents: rupeesToCents(a.amount) ?? 0, epf_applicable: a.epf_applicable }));
    try {
      if (profile) {
        await request(`/payroll/profiles/${profile.id}/`, { method: "PATCH", body });
        setSaved(true);
        onSaved();
      } else {
        const res = await request<PayProfile>("/payroll/profiles/", { body: { ...body, user: Number(user) } });
        router.push(href(`/payroll/people/${res.id}`));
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
      {saved && <Alert tone="green">{p.saved}</Alert>}
      {!profile && (
        <Card>
          <Field label={p.person} error={err.user}>
            {candidates.data ? (
              <Select
                required
                placeholder={p.choosePerson}
                value={user}
                onChange={(e) => setUser(e.target.value)}
                options={candidates.data.map((c): [string, string] => [String(c.id), `${c.name} · ${c.role}`])}
              />
            ) : (
              <Loading />
            )}
          </Field>
        </Card>
      )}
      <Card>
        <p className="mb-3 text-sm text-zinc-500">{p.rateHint}</p>
        <div className="grid gap-3 sm:grid-cols-3">
          {MONEY.map((k) => (
            <Field key={k} label={p.fields[k]} error={err[k]}>
              <Input type="number" inputMode="decimal" min={0} step="0.01" {...bind(k)} />
            </Field>
          ))}
        </div>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          <Field label={p.fields.designation}>
            <Input {...bind("designation")} />
          </Field>
          <Field label={p.fields.epf_no} error={err.epf_no}>
            <Input {...bind("epf_no")} />
          </Field>
        </div>
        <div className="mt-3 flex flex-col gap-2">
          <Checkbox label={p.fields.epf_etf} checked={epf} onChange={(e) => setEpf(e.target.checked)} />
          <Checkbox label={p.fields.is_active} checked={active} onChange={(e) => setActive(e.target.checked)} />
        </div>
      </Card>
      <Card title={p.allowances}>
        <div className="flex flex-col gap-2">
          {allowances.map((a, i) => (
            <div key={i} className="grid grid-cols-[1fr_9rem] items-center gap-2 sm:grid-cols-[1fr_9rem_auto_auto]">
              <Input
                placeholder={p.allowanceName}
                value={a.name}
                onChange={(e) => setAllowances(allowances.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))}
              />
              <Input
                type="number"
                min={0}
                step="0.01"
                placeholder={p.allowanceAmount}
                value={a.amount}
                onChange={(e) => setAllowances(allowances.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)))}
              />
              <Checkbox
                label={p.allowanceEpf}
                checked={a.epf_applicable}
                onChange={(e) => setAllowances(allowances.map((x, j) => (j === i ? { ...x, epf_applicable: e.target.checked } : x)))}
              />
              <Button tone="ghost" onClick={() => setAllowances(allowances.filter((_, j) => j !== i))}>
                {p.remove}
              </Button>
            </div>
          ))}
          <div>
            <Button tone="secondary" onClick={() => setAllowances([...allowances, { name: "", amount: "", epf_applicable: false }])}>
              {p.addAllowance}
            </Button>
          </div>
        </div>
      </Card>
      <Card>
        <div className="grid gap-3 sm:grid-cols-2">
          {(["bank_name", "bank_branch", "account_name", "account_no"] as const).map((k) => (
            <Field key={k} label={p.fields[k]}>
              <Input {...bind(k)} />
            </Field>
          ))}
        </div>
        <div className="mt-3">
          <Field label={p.fields.notes}>
            <Textarea rows={2} {...bind("notes")} />
          </Field>
        </div>
      </Card>
      <div>
        <Button type="submit" disabled={busy || (!profile && !user)}>
          {t.ui.save}
        </Button>
      </div>
    </form>
  );
}
