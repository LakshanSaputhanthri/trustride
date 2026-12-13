"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Alert, Badge, Empty, Loading } from "@/components/admin/ui";
import { ApiError, type Page } from "@/lib/api";
import { bff } from "@/lib/bff";
import { formatDateTime, formatLKR } from "@/lib/format";
import type { Dictionary } from "@/lib/i18n";

import { STATUS_TONE, type CustomerBooking } from "./types";

export function MyBookings({ lang, t }: { lang: string; t: Dictionary }) {
  const router = useRouter();
  const [data, setData] = useState<Page<CustomerBooking> | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let cancelled = false;
    bff<Page<CustomerBooking>>("/my/bookings/", { locale: lang }).then(
      (d) => !cancelled && setData(d),
      (e) => {
        if (cancelled) return;
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          router.replace(`/${lang}/login?next=${encodeURIComponent(`/${lang}/my/bookings`)}`);
        } else setError(e);
      },
    );
    return () => {
      cancelled = true;
    };
  }, [lang, router]);

  if (error) return <Alert>{t.auth.genericError}</Alert>;
  if (!data) return <Loading />;
  if (data.results.length === 0) return <Empty>{t.booking.none}</Empty>;
  return (
    <ul className="flex w-full flex-col gap-3">
      {data.results.map((b) => (
        <li key={b.reference}>
          <Link
            href={`/${lang}/my/bookings/${b.reference}`}
            className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-zinc-200 bg-white p-4 hover:shadow-sm"
          >
            <div>
              <p className="font-semibold">
                {b.vehicle.make} {b.vehicle.model}
              </p>
              <p className="text-sm text-zinc-500">
                {formatDateTime(b.start_at, lang)} → {formatDateTime(b.end_at, lang)}
              </p>
              <p className="text-xs text-zinc-400">{b.reference}</p>
            </div>
            <div className="flex flex-col items-end gap-1">
              <Badge tone={STATUS_TONE[b.status]}>{t.booking.statuses[b.status as keyof typeof t.booking.statuses]}</Badge>
              <span className="text-sm font-medium">{formatLKR(b.grand_total_cents)}</span>
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}
