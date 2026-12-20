"use client";

import { useEffect, useMemo } from "react";

import { useAdmin } from "@/lib/admin/context";
import { fill } from "@/lib/i18n";

/** Most photos a vehicle can have (the API refuses more). */
export const MAX_PHOTOS = 5;
const TYPES = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;

/** Choose up to MAX_PHOTOS photos before the vehicle exists; they upload after it is saved.
 * The first photo is the one shown on the website's vehicle card. */
export function PhotoPicker({ files, onChange }: { files: File[]; onChange: (files: File[]) => void }) {
  const { t } = useAdmin();
  const ph = t.fleet.photos;
  const previews = useMemo(() => files.map((f) => URL.createObjectURL(f)), [files]);
  useEffect(() => () => previews.forEach((u) => URL.revokeObjectURL(u)), [previews]);

  function add(e: React.ChangeEvent<HTMLInputElement>) {
    const picked = Array.from(e.target.files ?? []).filter((f) => TYPES.includes(f.type) && f.size <= MAX_BYTES);
    e.target.value = "";
    onChange([...files, ...picked].slice(0, MAX_PHOTOS));
  }

  return (
    <div className="flex flex-col gap-3">
      <p className="text-xs text-zinc-500">
        {ph.hint} · {fill(ph.limit, { n: files.length, max: MAX_PHOTOS })} · {ph.firstIsCover}
      </p>
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {previews.map((src, i) => (
          <li key={src} className="relative overflow-hidden rounded-lg border border-zinc-200">
            {/* eslint-disable-next-line @next/next/no-img-element -- local preview */}
            <img src={src} alt="" className="aspect-[4/3] w-full object-cover" />
            {i === 0 && <span className="absolute left-2 top-2 rounded bg-zinc-900/80 px-1.5 py-0.5 text-xs text-white">{ph.cover}</span>}
            <button
              type="button"
              onClick={() => onChange(files.filter((_, j) => j !== i))}
              className="absolute right-2 top-2 rounded bg-white/90 px-1.5 py-0.5 text-xs text-red-700 shadow"
              aria-label={t.ui.delete}
            >
              ✕
            </button>
          </li>
        ))}
        {files.length < MAX_PHOTOS && (
          <li>
            <label className="flex aspect-[4/3] cursor-pointer flex-col items-center justify-center gap-1 rounded-lg border-2 border-dashed border-zinc-300 text-sm text-zinc-500 hover:border-zinc-400 hover:bg-zinc-50">
              <span className="text-2xl leading-none">+</span>
              {ph.add}
              <input type="file" accept={TYPES.join(",")} multiple className="hidden" onChange={add} />
            </label>
          </li>
        )}
      </ul>
    </div>
  );
}
