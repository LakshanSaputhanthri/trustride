"use client";

import { useState } from "react";

import { useAdmin } from "@/lib/admin/context";
import { formatLKR, formatMonth } from "@/lib/format";

export type SeriesPoint = { year: number; month: number; earned_cents: number; cash_cents: number };

const SERIES = "#257de0"; // validated categorical slot 1 (passes contrast on white)
const BAR_MAX = 24;
const PLOT_H = 160;

function shortMonth(year: number, month: number, lang: string) {
  return new Date(Date.UTC(year, month - 1, 1)).toLocaleDateString(lang === "si" ? "si-LK" : "en-GB", {
    month: "short",
    timeZone: "UTC",
  });
}

/** Earned per month: one series, so no legend. The selected month carries the only
 * printed value; every column has a hover/focus tooltip; a table view follows. */
export function EarnedChart({ series, selected }: { series: SeriesPoint[]; selected: { year: number; month: number } }) {
  const { t, lang } = useAdmin();
  const rp = t.reports;
  const [active, setActive] = useState<number | null>(null);
  const max = Math.max(1, ...series.map((p) => p.earned_cents));
  // A rounded axis top so the gridline reads as a clean number.
  const step = 10 ** Math.floor(Math.log10(max));
  const top = Math.ceil(max / step) * step;
  const selIndex = series.findIndex((p) => p.year === selected.year && p.month === selected.month);
  const shown = active ?? null;

  return (
    <figure>
      <figcaption className="mb-3 text-sm font-medium">{rp.trend}</figcaption>
      <div className="relative pt-3" onMouseLeave={() => setActive(null)}>
        {/* Recessive gridlines: baseline + top + midpoint. */}
        <div className="pointer-events-none absolute inset-x-0 top-3" style={{ height: PLOT_H }} aria-hidden>
          {[0, 0.5, 1].map((f) => (
            <div key={f} className="absolute inset-x-0 flex items-center" style={{ bottom: f * PLOT_H }}>
              <span className="w-16 shrink-0 pr-2 text-right text-[11px] text-zinc-400 tabular-nums">
                {formatLKR(Math.round(top * f)).replace("Rs ", "")}
              </span>
              <span className={`h-px flex-1 ${f === 0 ? "bg-zinc-300" : "bg-zinc-100"}`} />
            </div>
          ))}
        </div>
        <div className="relative ml-16 grid grid-cols-12" style={{ height: PLOT_H }} role="list">
          {series.map((p, i) => {
            const h = (p.earned_cents / top) * PLOT_H;
            const label = `${formatMonth(p.year, p.month, lang)}: ${rp.earned} ${formatLKR(p.earned_cents)}, ${rp.cashReceived} ${formatLKR(p.cash_cents)}`;
            return (
              <div
                key={`${p.year}-${p.month}`}
                role="listitem"
                tabIndex={0}
                aria-label={label}
                onMouseEnter={() => setActive(i)}
                onFocus={() => setActive(i)}
                onBlur={() => setActive(null)}
                className="relative flex h-full items-end justify-center outline-none focus-visible:bg-zinc-50"
              >
                {i === selIndex && p.earned_cents > 0 && shown === null && (
                  <span
                    className="absolute whitespace-nowrap text-[11px] font-medium text-zinc-700 tabular-nums"
                    style={{ bottom: h + 4 }}
                  >
                    {formatLKR(p.earned_cents)}
                  </span>
                )}
                {p.earned_cents > 0 && (
                  <span
                    className="block rounded-t"
                    style={{ width: `min(${BAR_MAX}px, 70%)`, height: Math.max(2, h), background: SERIES, opacity: shown === null || shown === i ? 1 : 0.55 }}
                  />
                )}
              </div>
            );
          })}
        </div>
        {shown !== null && (
          <div
            className="pointer-events-none absolute z-10 whitespace-nowrap rounded-lg border border-zinc-200 bg-white px-3 py-2 text-xs shadow-md"
            // Open toward the middle so it never runs off either edge.
            style={{
              left: `calc(4rem + (100% - 4rem) * ${(shown + 0.5) / 12})`,
              top: 0,
              transform: shown >= 6 ? "translateX(calc(-100% - 16px))" : "translateX(16px)",
            }}
          >
            <p className="mb-1 font-medium text-zinc-900">{formatMonth(series[shown].year, series[shown].month, lang)}</p>
            <p className="flex items-center gap-1.5 text-zinc-700">
              <span className="inline-block h-2 w-2 rounded-sm" style={{ background: SERIES }} />
              {rp.earned}: <span className="font-medium tabular-nums">{formatLKR(series[shown].earned_cents)}</span>
            </p>
            <p className="text-zinc-500">
              {rp.cashReceived}: <span className="tabular-nums">{formatLKR(series[shown].cash_cents)}</span>
            </p>
          </div>
        )}
        <div className="ml-16 mt-1 grid grid-cols-12 text-center text-[11px] text-zinc-500" aria-hidden>
          {series.map((p, i) => (
            <span key={i} className={i === selIndex ? "font-medium text-zinc-900" : ""}>
              {shortMonth(p.year, p.month, lang)}
            </span>
          ))}
        </div>
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-zinc-500">{rp.trendTable}</summary>
        <table className="mt-2 w-full max-w-md text-left">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="py-1 font-medium">{rp.month}</th>
              <th className="py-1 text-right font-medium">{rp.earnedCol}</th>
              <th className="py-1 text-right font-medium">{rp.cashReceived}</th>
            </tr>
          </thead>
          <tbody className="tabular-nums">
            {series.map((p) => (
              <tr key={`${p.year}-${p.month}`} className="border-t border-zinc-100">
                <td className="py-1">{formatMonth(p.year, p.month, lang)}</td>
                <td className="py-1 text-right">{formatLKR(p.earned_cents)}</td>
                <td className="py-1 text-right">{formatLKR(p.cash_cents)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
