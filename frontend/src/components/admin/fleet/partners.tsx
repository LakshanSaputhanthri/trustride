"use client";

import Link from "next/link";
import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";

import { Alert, apiErrors, Badge, Button, LinkButton, Card, Checkbox, Empty, Field, Input, Loading, PageHeader, Table, Td, Textarea } from "../ui";
import type { PartnerOwner } from "./types";

const FIELDS = ["name", "phone", "email", "nic", "bank_name", "bank_branch", "bank_account_name", "bank_account_no"] as const;

export function PartnersPage() {
  const { t, request, isAdmin, href } = useAdmin();
  const [search, setSearch] = useState("");
  const { data, reload, loading } = useResource<Page<PartnerOwner>>(`/fleet/partners/?search=${encodeURIComponent(search)}`);
  const [editing, setEditing] = useState<PartnerOwner | "new" | null>(null);
  const p = t.fleet.partner;

  async function remove(owner: PartnerOwner) {
    if (!window.confirm(t.ui.confirmDelete)) return;
    try {
      await request(`/fleet/partners/${owner.id}/`, { method: "DELETE" });
      reload();
    } catch (err) {
      window.alert(apiErrors(err, t.auth.genericError).general);
    }
  }

  return (
    <>
      <PageHeader title={t.admin.nav.partners} actions={!editing && <Button onClick={() => setEditing("new")}>{p.add}</Button>} />
      {editing && (
        <PartnerForm
          owner={editing === "new" ? undefined : editing}
          onDone={(saved) => {
            setEditing(null);
            if (saved) reload();
          }}
        />
      )}
      <Input className="mb-4 max-w-xs" placeholder={t.ui.search} value={search} onChange={(e) => setSearch(e.target.value)} />
      {loading && !data ? (
        <Loading />
      ) : data?.results.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <Table head={[p.name, p.phone, p.nic, p.bank_name, p.vehicles, ""]}>
          {data?.results.map((o) => (
            <tr key={o.id}>
              <Td className="font-medium">
                <Link href={href(`/fleet/partners/${o.id}`)} className="underline-offset-2 hover:underline">
                  {o.name}
                </Link>{" "}
                {!o.is_active && <Badge>{t.fleet.choices.status.inactive}</Badge>}
              </Td>
              <Td>{o.phone}</Td>
              <Td>{o.nic || "-"}</Td>
              <Td>
                {o.bank_name || "-"}
                {o.bank_account_no && <span className="block text-xs text-zinc-500">{o.bank_account_no}</span>}
              </Td>
              <Td>{o.vehicle_count}</Td>
              <Td className="whitespace-nowrap text-right">
                <LinkButton tone="ghost" href={href(`/fleet/partners/${o.id}`)}>
                  {p.view}
                </LinkButton>
                <Button tone="ghost" onClick={() => setEditing(o)}>
                  {t.ui.edit}
                </Button>
                {isAdmin && (
                  <Button tone="danger" onClick={() => void remove(o)}>
                    {t.ui.delete}
                  </Button>
                )}
              </Td>
            </tr>
          ))}
        </Table>
      )}
    </>
  );
}

export function PartnerForm({
  owner,
  onDone,
  bare = false,
}: {
  owner?: PartnerOwner;
  onDone: (saved: boolean, result?: PartnerOwner) => void;
  /** Without the surrounding card, and always active: for adding one inside a Modal. */
  bare?: boolean;
}) {
  const { t, request } = useAdmin();
  const p = t.fleet.partner;
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [general, setGeneral] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    e.stopPropagation(); // inside a Modal, React would otherwise pass the submit on to the page's form
    const fd = new FormData(e.currentTarget);
    const body: Record<string, unknown> = Object.fromEntries(fd.entries());
    body.is_active = bare || fd.get("is_active") === "on";
    setBusy(true);
    setErrors({});
    setGeneral(null);
    try {
      const result = owner
        ? await request<PartnerOwner>(`/fleet/partners/${owner.id}/`, { method: "PATCH", body })
        : await request<PartnerOwner>("/fleet/partners/", { body });
      onDone(true, result);
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setErrors(r.fields);
      setGeneral(r.general);
    } finally {
      setBusy(false);
    }
  }

  const form = (
      <form onSubmit={submit} className={`grid gap-4 sm:grid-cols-2 ${bare ? "" : "lg:grid-cols-4"}`}>
        {general && <div className="sm:col-span-full"><Alert>{general}</Alert></div>}
        {FIELDS.map((key) => (
          <Field key={key} label={p[key]} error={errors[key]}>
            <Input name={key} defaultValue={owner?.[key] ?? ""} required={key === "name" || key === "phone"} type={key === "email" ? "email" : "text"} />
          </Field>
        ))}
        <Field label={p.address} className="sm:col-span-2">
          <Textarea name="address" rows={2} defaultValue={owner?.address ?? ""} />
        </Field>
        <Field label={t.fleet.doc.notes} className="sm:col-span-2">
          <Textarea name="notes" rows={2} defaultValue={owner?.notes ?? ""} />
        </Field>
        {!bare && <Checkbox name="is_active" label={p.active} defaultChecked={owner?.is_active ?? true} />}
        <div className="flex justify-end gap-2 sm:col-span-full">
          <Button tone="secondary" onClick={() => onDone(false)}>
            {t.ui.cancel}
          </Button>
          <Button type="submit" disabled={busy}>
            {t.ui.save}
          </Button>
        </div>
      </form>
  );
  if (bare) return form;
  return (
    <Card title={owner ? `${t.ui.edit}: ${owner.name}` : p.add} className="mb-6">
      {form}
    </Card>
  );
}
