"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import type { Me } from "@/lib/api";
import { bff } from "@/lib/bff";
import type { Dictionary } from "@/lib/i18n";

export function UserMenu({ lang, t }: { lang: string; t: Dictionary }) {
  const router = useRouter();
  const pathname = usePathname();
  const [me, setMe] = useState<Me | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    bff<Me>("/auth/me/").then(
      (u) => !cancelled && setMe(u),
      () => !cancelled && setMe(null),
    );
    return () => {
      cancelled = true;
    };
  }, [pathname]); // re-check after login/logout navigations

  if (me === undefined) return null;
  if (me === null) {
    return (
      <Link href={`/${lang}/login`} className="text-sm font-medium hover:underline">
        {t.common.login}
      </Link>
    );
  }
  return (
    <div className="flex items-center gap-4 text-sm">
      <Link href={`/${lang}/my/bookings`} className="font-medium hover:underline">
        {t.site.myBookings}
      </Link>
      <button
        type="button"
        className="text-zinc-500 hover:underline"
        onClick={async () => {
          await bff("/auth/logout/", { method: "POST" });
          setMe(null);
          router.push(`/${lang}`);
        }}
      >
        {t.common.logout}
      </button>
    </div>
  );
}
