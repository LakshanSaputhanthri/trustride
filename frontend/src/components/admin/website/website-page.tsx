"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { SiteTemplate, SiteTexts } from "@/lib/api";

import { Alert, apiErrors, Button, Card, Field, Input, Loading, PageHeader, Select, Textarea } from "../ui";
import { ItemList } from "./item-list";

type Settings = SiteTexts & {
  template: SiteTemplate;
  brand_color: string;
  logo_url: string | null;
  hero_image_url: string | null;
  whatsapp: string;
  facebook_url: string;
  instagram_url: string;
  map_url: string;
  company_phone: string;
  company_email: string;
  company_address: string;
  default_language: string;
};
type Errors = { fields: Record<string, string>; general: string | null };

const TEXT_KEYS = ["hero_title", "hero_subtitle", "about", "opening_hours", "meta_description"] as const;
const LONG = new Set(["about"]);
const ROOT_DOMAIN = process.env.NEXT_PUBLIC_ROOT_DOMAIN ?? "localhost:3000";

export function WebsitePage() {
  const { t, company, lang } = useAdmin();
  const { data } = useResource<Settings>("/site/");
  const siteUrl = company ? `${typeof window === "undefined" ? "http:" : window.location.protocol}//${company.company_slug}.${ROOT_DOMAIN}/${lang}` : "#";

  return (
    <>
      <PageHeader
        title={t.website.title}
        actions={
          <a href={siteUrl} target="_blank" rel="noopener noreferrer" className="rounded-lg border border-zinc-300 bg-white px-3.5 py-2 text-sm font-medium hover:bg-zinc-50">
            {t.website.view} ↗
          </a>
        }
      />
      {!data ? <Loading /> : <WebsiteForm initial={data} />}
      {data && (
        <div className="mt-4 flex max-w-4xl flex-col gap-4">
          <ItemList kind="highlights" />
          <ItemList kind="faqs" />
        </div>
      )}
    </>
  );
}

function WebsiteForm({ initial }: { initial: Settings }) {
  const { t, request, isAdmin } = useAdmin();
  const w = t.website;
  const [f, setF] = useState<Settings>(initial);
  const [errors, setErrors] = useState<Errors | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);
  const readOnly = !isAdmin;
  const err = errors?.fields ?? {};

  const set = <K extends keyof Settings>(k: K, v: Settings[K]) => {
    setF({ ...f, [k]: v });
    setSaved(false);
  };
  const text = (k: keyof Settings) => ({
    value: (f[k] as string) ?? "",
    disabled: readOnly,
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) => set(k, e.target.value as never),
  });

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrors(null);
    try {
      // Images are uploaded on their own; send everything else.
      const body: Partial<Settings> = { ...f };
      delete body.logo_url;
      delete body.hero_image_url;
      await request("/site/", { method: "PATCH", body });
      setSaved(true);
    } catch (error) {
      setErrors(apiErrors(error, t.auth.genericError));
    } finally {
      setBusy(false);
    }
  }

  async function uploadImage(field: "logo" | "hero_image", file: File | null) {
    setErrors(null);
    const fd = new FormData();
    fd.set(field, file ?? "");
    try {
      const res = await request<Settings>("/site/", { method: "PATCH", body: fd });
      // Only take the new image URLs, so unsaved text edits stay in the form.
      setF((cur) => ({ ...cur, logo_url: res.logo_url, hero_image_url: res.hero_image_url }));
    } catch (error) {
      setErrors(apiErrors(error, t.auth.genericError));
    }
  }

  return (
    <form onSubmit={save} className="flex max-w-4xl flex-col gap-4">
      {errors?.general && <Alert>{errors.general}</Alert>}
      {Object.keys(err).length > 0 && !errors?.general && <Alert>{Object.values(err)[0]}</Alert>}
      {saved && <Alert tone="green">{w.saved}</Alert>}

      <Card title={w.template}>
        <div className="grid gap-3 sm:grid-cols-3">
          {(["classic", "split", "minimal"] as const).map((key) => (
            <label
              key={key}
              className={`flex cursor-pointer flex-col gap-2 rounded-xl border-2 p-3 ${f.template === key ? "border-zinc-900" : "border-zinc-200 hover:border-zinc-400"}`}
            >
              <input type="radio" name="template" value={key} className="sr-only" checked={f.template === key} disabled={readOnly} onChange={() => set("template", key)} />
              <TemplatePreview kind={key} color={f.brand_color} />
              <span className="font-medium">{w.templates[key].name}</span>
              <span className="text-xs text-zinc-500">{w.templates[key].hint}</span>
            </label>
          ))}
        </div>
      </Card>

      <Card title={w.look}>
        <div className="grid gap-5 sm:grid-cols-3">
          <Field label={w.brandColor} error={err.brand_color}>
            <div className="flex items-center gap-2">
              <input
                type="color"
                value={/^#[0-9a-f]{6}$/i.test(f.brand_color) ? f.brand_color : "#000000"}
                disabled={readOnly}
                onChange={(e) => set("brand_color", e.target.value)}
                className="h-10 w-12 cursor-pointer rounded border border-zinc-300"
              />
              <Input className="w-28 font-mono" maxLength={7} {...text("brand_color")} />
            </div>
          </Field>
          <ImageField label={w.logo} url={f.logo_url} readOnly={readOnly} onChange={(file) => void uploadImage("logo", file)} contain />
          <ImageField label={w.heroImage} hint={w.heroImageHint} url={f.hero_image_url} readOnly={readOnly} onChange={(file) => void uploadImage("hero_image", file)} />
        </div>
      </Card>

      <Card title={w.texts}>
        <p className="mb-3 text-sm text-zinc-500">{w.sinhalaHint}</p>
        <div className="flex flex-col gap-4">
          {TEXT_KEYS.map((key) => {
            const Comp = LONG.has(key) ? Textarea : Input;
            const extra = LONG.has(key) ? { rows: 5 } : {};
            return (
              <div key={key} className="grid gap-3 sm:grid-cols-2">
                <Field label={`${w.fields[key]} · ${w.english}`} error={err[`${key}_en`]}>
                  <Comp {...extra} {...text(`${key}_en` as keyof Settings)} />
                </Field>
                <Field label={`${w.fields[key]} · ${w.sinhala}`} error={err[`${key}_si`]}>
                  <Comp lang="si" {...extra} {...text(`${key}_si` as keyof Settings)} />
                </Field>
              </div>
            );
          })}
        </div>
      </Card>

      <Card title={w.contact}>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={w.phone} error={err.company_phone}>
            <Input {...text("company_phone")} />
          </Field>
          <Field label={w.email} error={err.company_email}>
            <Input type="email" {...text("company_email")} />
          </Field>
          <Field label={w.whatsapp} error={err.whatsapp}>
            <Input placeholder="07X XXX XXXX" {...text("whatsapp")} />
          </Field>
          <Field label={w.defaultLanguage}>
            <Select options={{ en: "English", si: "සිංහල" }} {...text("default_language")} />
          </Field>
          <Field label={w.address} error={err.company_address}>
            <Textarea rows={3} {...text("company_address")} />
          </Field>
          <div className="flex flex-col gap-3">
            <Field label={w.facebook} error={err.facebook_url}>
              <Input type="url" {...text("facebook_url")} />
            </Field>
            <Field label={w.instagram} error={err.instagram_url}>
              <Input type="url" {...text("instagram_url")} />
            </Field>
            <Field label={w.map} error={err.map_url}>
              <Input type="url" {...text("map_url")} />
            </Field>
          </div>
        </div>
      </Card>

      {!readOnly && (
        <div className="sticky bottom-4 z-10">
          <Button type="submit" disabled={busy} className="shadow-lg">
            {t.ui.save}
          </Button>
        </div>
      )}
    </form>
  );
}

function ImageField({
  label,
  hint,
  url,
  readOnly,
  onChange,
  contain = false,
}: {
  label: string;
  hint?: string;
  url: string | null;
  readOnly: boolean;
  onChange: (file: File | null) => void;
  contain?: boolean;
}) {
  const { t } = useAdmin();
  return (
    <Field label={label} hint={hint}>
      <div className="flex flex-col gap-2">
        <div className="flex h-24 items-center justify-center overflow-hidden rounded-lg border border-dashed border-zinc-300 bg-zinc-50">
          {url && (
            // eslint-disable-next-line @next/next/no-img-element -- uploaded image on the API host
            <img src={url} alt="" className={`h-full w-full ${contain ? "object-contain p-2" : "object-cover"}`} />
          )}
        </div>
        {!readOnly && (
          <div className="flex gap-2">
            <label className="cursor-pointer rounded-lg border border-zinc-300 bg-white px-3 py-1.5 text-sm font-medium hover:bg-zinc-50">
              {t.website.upload}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                className="sr-only"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (file) onChange(file);
                  e.target.value = "";
                }}
              />
            </label>
            {url && (
              <Button tone="ghost" onClick={() => onChange(null)}>
                {t.website.remove}
              </Button>
            )}
          </div>
        )}
      </div>
    </Field>
  );
}

/** Tiny wireframe of each template. */
function TemplatePreview({ kind, color }: { kind: SiteTemplate; color: string }) {
  const bar = <div className="h-1.5 w-10 rounded bg-current opacity-70" />;
  return (
    <div className="flex h-24 flex-col overflow-hidden rounded-md border border-zinc-200 bg-white text-zinc-400">
      <div className="h-3 shrink-0" style={kind === "split" ? { background: color } : { borderBottom: "1px solid #e4e4e7" }} />
      {kind === "classic" && (
        <div className="flex flex-1 flex-col items-center justify-center gap-1 text-white" style={{ background: color }}>
          {bar}
          <div className="h-1 w-16 rounded bg-white/60" />
        </div>
      )}
      {kind === "split" && (
        <div className="flex flex-1 items-center gap-2 px-2" style={{ background: `color-mix(in srgb, ${color} 10%, white)` }}>
          <div className="flex flex-1 flex-col gap-1" style={{ color }}>
            {bar}
            <div className="h-1 w-12 rounded bg-zinc-300" />
          </div>
          <div className="h-12 w-14 rounded" style={{ background: color }} />
        </div>
      )}
      {kind === "minimal" && (
        <div className="flex flex-1 flex-col justify-center gap-1 border-l-4 pl-2 ml-3 my-3" style={{ borderColor: color }}>
          <div className="h-2 w-16 rounded bg-zinc-800" />
          <div className="h-1 w-12 rounded bg-zinc-300" />
        </div>
      )}
    </div>
  );
}
