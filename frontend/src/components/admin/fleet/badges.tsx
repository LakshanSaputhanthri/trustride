"use client";

import { useAdmin } from "@/lib/admin/context";
import { formatDate, formatKm } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Badge, type BadgeTone } from "../ui";
import type { ServiceDue, Vehicle } from "./types";

export function ComplianceBadge({ problems }: { problems: string[] }) {
  const { t } = useAdmin();
  if (problems.length === 0) return <Badge tone="green">{t.fleet.compliance.ok}</Badge>;
  return (
    <span className="flex flex-wrap gap-1">
      {problems.map((p) => {
        const [doc, kind] = p.split(":");
        const docName = t.fleet.choices.doc_type[doc as keyof typeof t.fleet.choices.doc_type] ?? doc;
        const tmpl = kind === "missing" ? t.fleet.compliance.missing : t.fleet.compliance.expired;
        return (
          <Badge key={p} tone="red">
            {fill(tmpl, { doc: docName })}
          </Badge>
        );
      })}
    </span>
  );
}

const SERVICE_TONES: Record<ServiceDue["status"], BadgeTone> = {
  unknown: "zinc",
  ok: "green",
  due_soon: "amber",
  overdue: "red",
};

export function ServiceBadge({ due, detail = false }: { due: ServiceDue; detail?: boolean }) {
  const { t, lang } = useAdmin();
  return (
    <span className="flex flex-col gap-1">
      <span>
        <Badge tone={SERVICE_TONES[due.status]}>{t.fleet.service[due.status]}</Badge>
      </span>
      {detail && due.status !== "unknown" && (
        <span className="text-xs text-zinc-500">
          {fill(t.fleet.service.nextDue, { km: formatKm(due.next_km), date: formatDate(due.next_date, lang) })}
        </span>
      )}
    </span>
  );
}

const STATUS_TONES: Record<Vehicle["status"], BadgeTone> = { active: "green", maintenance: "amber", inactive: "zinc" };

export function VehicleStatusBadge({ status }: { status: Vehicle["status"] }) {
  const { t } = useAdmin();
  return <Badge tone={STATUS_TONES[status]}>{t.fleet.choices.status[status]}</Badge>;
}

export function DocStatusBadge({ status, daysLeft }: { status: "valid" | "expiring" | "expired"; daysLeft: number | null }) {
  const { t } = useAdmin();
  const tone: BadgeTone = status === "valid" ? "green" : status === "expiring" ? "amber" : "red";
  const extra =
    daysLeft === null
      ? ""
      : daysLeft < 0
        ? ` · ${fill(t.fleet.summary.expiredAgo, { days: -daysLeft })}`
        : status === "expiring"
          ? ` · ${fill(t.fleet.summary.daysLeft, { days: daysLeft })}`
          : "";
  return (
    <Badge tone={tone}>
      {t.fleet.doc[status]}
      {extra}
    </Badge>
  );
}
