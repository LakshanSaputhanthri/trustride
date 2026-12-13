"use client";

import { useState } from "react";

import { SiteIcon } from "@/components/site/icons";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";

import { apiErrors, Button, Card, Field, Input, Select, Textarea } from "../ui";

type Kind = "highlights" | "faqs";
type Item = Record<string, string | number> & { id: number; sort_order: number };

/** Field pairs (English/Sinhala) edited for each kind of item. */
const CONFIG: Record<Kind, { fields: [string, "short" | "long"][]; titleField: string }> = {
  highlights: { fields: [["title", "short"], ["text", "short"]], titleField: "title_en" },
  faqs: { fields: [["question", "short"], ["answer", "long"]], titleField: "question_en" },
};

function blank(kind: Kind, nextOrder: number): Omit<Item, "id"> {
  const item: Record<string, string | number> = { sort_order: nextOrder };
  for (const [f] of CONFIG[kind].fields) item[`${f}_en`] = item[`${f}_si`] = "";
  if (kind === "highlights") item.icon = "star";
  return item as Omit<Item, "id">;
}

export function ItemList({ kind }: { kind: Kind }) {
  const { t, isAdmin } = useAdmin();
  const w = t.website;
  const { data, reload } = useResource<Item[]>(`/site/${kind}/`);
  const [adding, setAdding] = useState(false);
  const items = data ?? [];
  const nextOrder = items.length ? Math.max(...items.map((i) => i.sort_order)) + 1 : 0;

  return (
    <Card
      title={kind === "highlights" ? w.highlights : w.faqs}
      actions={
        isAdmin && !adding ? (
          <Button tone="secondary" onClick={() => setAdding(true)}>
            {w.addItem}
          </Button>
        ) : null
      }
    >
      {kind === "highlights" && <p className="mb-3 text-sm text-zinc-500">{w.highlightsHint}</p>}
      <div className="flex flex-col divide-y divide-zinc-100">
        {items.map((item) => (
          <ItemRow key={`${item.id}-${JSON.stringify(item)}`} kind={kind} item={item} onChange={reload} />
        ))}
        {adding && (
          <ItemEditor
            kind={kind}
            initial={blank(kind, nextOrder)}
            onDone={(changed) => {
              setAdding(false);
              if (changed) reload();
            }}
          />
        )}
      </div>
    </Card>
  );
}

function ItemRow({ kind, item, onChange }: { kind: Kind; item: Item; onChange: () => void }) {
  const { t, isAdmin, request } = useAdmin();
  const [editing, setEditing] = useState(false);
  if (editing) {
    return (
      <ItemEditor
        kind={kind}
        initial={item}
        onDone={(changed) => {
          setEditing(false);
          if (changed) onChange();
        }}
      />
    );
  }
  const [second] = CONFIG[kind].fields[1];
  return (
    <div className="flex items-start gap-3 py-3">
      {kind === "highlights" && <SiteIcon name={String(item.icon)} className="mt-0.5 h-5 w-5 text-zinc-500" />}
      <div className="flex-1">
        <p className="font-medium">{item[CONFIG[kind].titleField]}</p>
        {item[`${second}_en`] && <p className="line-clamp-2 text-sm text-zinc-500">{item[`${second}_en`]}</p>}
      </div>
      {isAdmin && (
        <div className="flex gap-1">
          <Button tone="ghost" onClick={() => setEditing(true)}>
            {t.ui.edit}
          </Button>
          <Button
            tone="ghost"
            onClick={async () => {
              await request(`/site/${kind}/${item.id}/`, { method: "DELETE" });
              onChange();
            }}
          >
            {t.ui.delete}
          </Button>
        </div>
      )}
    </div>
  );
}

function ItemEditor({ kind, initial, onDone }: { kind: Kind; initial: Omit<Item, "id"> & { id?: number }; onDone: (changed: boolean) => void }) {
  const { t, request } = useAdmin();
  const w = t.website;
  const [f, setF] = useState<Record<string, string | number>>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const labels: Record<string, string> = { title: w.itemTitle, text: w.itemText, question: w.question, answer: w.answer };
  const bind = (k: string) => ({
    value: String(f[k] ?? ""),
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => setF({ ...f, [k]: e.target.value }),
  });

  async function save() {
    setBusy(true);
    try {
      if (initial.id) await request(`/site/${kind}/${initial.id}/`, { method: "PATCH", body: f });
      else await request(`/site/${kind}/`, { body: f });
      onDone(true);
    } catch (err) {
      setErrors(apiErrors(err, t.auth.genericError).fields);
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg bg-zinc-50 p-3 my-2">
      <div className="flex gap-3">
        {kind === "highlights" && (
          <Field label={w.icon}>
            <Select options={w.icons} {...bind("icon")} />
          </Field>
        )}
        <Field label={w.order}>
          <Input type="number" min={0} className="w-24" {...bind("sort_order")} />
        </Field>
      </div>
      {CONFIG[kind].fields.map(([field, size]) => {
        const Comp = size === "long" ? Textarea : Input;
        return (
          <div key={field} className="grid gap-3 sm:grid-cols-2">
            <Field label={`${labels[field]} · ${w.english}`} error={errors[`${field}_en`]}>
              <Comp {...(size === "long" ? { rows: 3 } : {})} {...bind(`${field}_en`)} />
            </Field>
            <Field label={`${labels[field]} · ${w.sinhala}`} error={errors[`${field}_si`]}>
              <Comp lang="si" {...(size === "long" ? { rows: 3 } : {})} {...bind(`${field}_si`)} />
            </Field>
          </div>
        );
      })}
      <div className="flex gap-2">
        <Button disabled={busy} onClick={() => void save()}>
          {t.ui.save}
        </Button>
        <Button tone="ghost" onClick={() => onDone(false)}>
          {t.ui.cancel}
        </Button>
      </div>
    </div>
  );
}
