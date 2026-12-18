"use client";

import { Alert, Button, Card, Loading } from "@/components/admin/ui";
import { ChangePasswordCard } from "@/components/change-password-card";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import { formatDate } from "@/lib/format";
import { fill } from "@/lib/i18n";

import type { DriverMe } from "./types";

export function ProfilePage() {
  const { t, lang, logout } = useAdmin();
  const d = t.driver;
  const { data } = useResource<DriverMe>("/driver/me/");
  if (!data) return <Loading />;
  const status = fill(d.licenceStatus[data.licence_status], { days: data.licence_days_left ?? 0 });

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-xl font-semibold">{d.profileTitle}</h1>
      <Card>
        <p className="text-lg font-semibold">{data.name || "-"}</p>
        <p className="text-sm text-zinc-600">
          {d.phone}: {data.phone}
        </p>
      </Card>
      <Card title={d.licence}>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
          <dt className="text-zinc-500">{d.licenceNo}</dt>
          <dd className="font-medium">{data.licence_no || "-"}</dd>
          <dt className="text-zinc-500">{d.licenceClasses}</dt>
          <dd className="font-medium">{data.licence_classes || "-"}</dd>
          <dt className="text-zinc-500">{d.licenceExpiry}</dt>
          <dd className="font-medium">{data.licence_expires_on ? formatDate(data.licence_expires_on, lang) : "-"}</dd>
        </dl>
        <div className="mt-3">{data.licence_status === "ok" ? <Alert tone="green">{status}</Alert> : <Alert>{status}</Alert>}</div>
      </Card>
      <ChangePasswordCard />
      <Button tone="secondary" className="py-3" onClick={() => void logout()}>
        {t.common.logout}
      </Button>
    </div>
  );
}
