"use client";

import { useState } from "react";

const SERIES = "#257de0"; // validated categorical slot 1, same as the revenue chart

export type BarRow = { key: string | number; label: string; sub?: string; values: number[] };
/** `wide` reserves room for long values (money) so every bar in a column shares one scale. */
export type BarColumn = { title: string; format: (v: number) => string; wide?: boolean };

/** Ranked horizontal bars. Each column is its own measure with its own scale
 * (small multiples, never two scales on one axis). One series per column, so no
 * legend; every bar is labelled with its value, and a table view follows. */
export function BarList({
  title,
  columns,
  rows,
  empty,
  tableLabel,
  nameLabel,
  limit = 8,
}: {
  title: string;
  columns: BarColumn[];
  rows: BarRow[];
  empty: string;
  tableLabel: string;
  nameLabel: string;
  limit?: number;
}) {
  const [active, setActive] = useState<BarRow["key"] | null>(null);
  const shown = rows.slice(0, limit);
  const max = columns.map((_, c) => Math.max(1, ...rows.map((r) => r.values[c])));

  return (
    <figure>
      <figcaption className="mb-3 text-sm font-medium">{title}</figcaption>
      {rows.length === 0 ? (
        <p className="text-sm text-zinc-500">{empty}</p>
      ) : (
        <>
          <div
            className="grid items-center gap-x-4 gap-y-2 text-sm"
            style={{ gridTemplateColumns: `minmax(7rem, 11rem) repeat(${columns.length}, minmax(0, 1fr))` }}
            onMouseLeave={() => setActive(null)}
          >
            <span />
            {columns.map((col) => (
              <span key={col.title} className="text-xs text-zinc-500">
                {col.title}
              </span>
            ))}
            {shown.map((r) => {
              const dim = active !== null && active !== r.key;
              const label = `${r.label}: ${columns.map((col, c) => `${col.title} ${col.format(r.values[c])}`).join(", ")}`;
              return (
                <div
                  key={r.key}
                  className="contents"
                  role="group"
                  tabIndex={0}
                  aria-label={label}
                  onMouseEnter={() => setActive(r.key)}
                  onFocus={() => setActive(r.key)}
                  onBlur={() => setActive(null)}
                >
                  <span className={`min-w-0 transition-opacity ${dim ? "opacity-55" : ""}`} title={label}>
                    <span className="block truncate font-medium">{r.label}</span>
                    {r.sub && <span className="block truncate text-xs text-zinc-500">{r.sub}</span>}
                  </span>
                  {columns.map((col, c) => (
                    <span key={col.title} className={`flex items-center gap-2 transition-opacity ${dim ? "opacity-55" : ""}`} title={label}>
                      <span className="h-3 min-w-0 flex-1">
                        <span
                          className="block h-full rounded-r"
                          style={{ width: `${(r.values[c] / max[c]) * 100}%`, minWidth: r.values[c] ? 3 : 0, background: SERIES }}
                        />
                      </span>
                      <span className={`${col.wide ? "w-20" : "w-8"} shrink-0 text-right text-xs tabular-nums text-zinc-700`}>{col.format(r.values[c])}</span>
                    </span>
                  ))}
                </div>
              );
            })}
          </div>
          <details className="mt-3 text-sm">
            <summary className="cursor-pointer text-zinc-500">{tableLabel}</summary>
            <table className="mt-2 w-full text-left">
              <thead className="text-xs text-zinc-500">
                <tr>
                  <th className="py-1 font-medium">{nameLabel}</th>
                  {columns.map((col) => (
                    <th key={col.title} className="py-1 text-right font-medium">
                      {col.title}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="tabular-nums">
                {rows.map((r) => (
                  <tr key={r.key} className="border-t border-zinc-100">
                    <td className="py-1">
                      {r.label} {r.sub && <span className="text-zinc-500">· {r.sub}</span>}
                    </td>
                    {columns.map((col, c) => (
                      <td key={col.title} className="py-1 text-right">
                        {col.format(r.values[c])}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </figure>
  );
}
