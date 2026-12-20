"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";

import { Alert, apiErrors, Button, Card, Empty } from "../ui";
import { MAX_PHOTOS } from "./photo-picker";
import type { Vehicle } from "./types";
import { fill } from "@/lib/i18n";

export function PhotosTab({ vehicle, onChange }: { vehicle: Vehicle; onChange: () => void }) {
  const { t, request } = useAdmin();
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function upload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    const fd = new FormData();
    fd.set("image", file);
    fd.set("sort_order", String(vehicle.photos.length));
    setBusy(true);
    setError(null);
    try {
      await request(`/fleet/vehicles/${vehicle.id}/photos/`, { body: fd });
      onChange();
    } catch (err) {
      const r = apiErrors(err, t.auth.genericError);
      setError(r.fields.image ?? r.general);
    } finally {
      setBusy(false);
    }
  }

  async function remove(photoId: number) {
    if (!window.confirm(t.ui.confirmDelete)) return;
    await request(`/fleet/vehicles/${vehicle.id}/photos/${photoId}/`, { method: "DELETE" });
    onChange();
  }

  return (
    <Card
      actions={
        vehicle.photos.length < MAX_PHOTOS && (
        <label className={`inline-flex cursor-pointer items-center rounded-lg bg-zinc-900 px-3.5 py-2 text-sm font-medium text-white ${busy ? "opacity-50" : ""}`}>
          {t.fleet.photos.add}
          <input type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={upload} disabled={busy} />
        </label>
        )
      }
    >
      <p className="mb-4 text-xs text-zinc-500">
        {t.fleet.photos.hint} · {fill(t.fleet.photos.limit, { n: vehicle.photos.length, max: MAX_PHOTOS })} · {t.fleet.photos.firstIsCover}
      </p>
      {error && <div className="mb-4"><Alert>{error}</Alert></div>}
      {vehicle.photos.length === 0 ? (
        <Empty>{t.ui.noResults}</Empty>
      ) : (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
          {vehicle.photos.map((p) => (
            <li key={p.id} className="group relative overflow-hidden rounded-lg border border-zinc-200">
              {/* eslint-disable-next-line @next/next/no-img-element -- photos come from the API host */}
              <img src={p.image} alt="" className="aspect-[4/3] w-full object-cover" />
              <Button tone="danger" className="absolute right-2 top-2 opacity-0 group-hover:opacity-100" onClick={() => void remove(p.id)}>
                {t.ui.delete}
              </Button>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
