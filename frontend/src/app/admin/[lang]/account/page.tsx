"use client";

import { Card } from "@/components/admin/ui";
import { ChangePasswordCard } from "@/components/change-password-card";
import { useAdmin } from "@/lib/admin/context";

export default function Page() {
  const { t, me } = useAdmin();
  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-semibold">{t.auth.myAccount}</h1>
      <Card>
        <p className="text-lg font-semibold">{me?.full_name || "-"}</p>
        <p className="text-sm text-zinc-600">{me?.email}</p>
        <p className="text-sm text-zinc-600">{me?.phone}</p>
      </Card>
      <ChangePasswordCard />
    </div>
  );
}
