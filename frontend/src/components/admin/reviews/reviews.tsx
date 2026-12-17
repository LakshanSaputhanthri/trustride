"use client";

import { useState } from "react";

import { Stars } from "@/components/site/home-sections";
import { useAdmin } from "@/lib/admin/context";
import { useResource } from "@/lib/admin/use-resource";
import type { Page } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { fill } from "@/lib/i18n";

import { Alert, apiErrors, Badge, Button, Card, Checkbox, Empty, Loading, PageHeader, Textarea } from "../ui";

type Review = {
  id: number;
  reference: string;
  customer_name: string;
  customer_phone: string;
  vehicle: string;
  rating: number;
  comment: string;
  status: "pending" | "published" | "hidden";
  reply: string;
  display_name: string;
  is_positive: boolean;
  created_at: string;
};
type Summary = { average: number | null; count: number; by_rating: Record<string, number>; pending: number };

const TONE = { pending: "amber", published: "green", hidden: "zinc" } as const;

export function ReviewsPage() {
  const { t, isAdmin } = useAdmin();
  const r = t.reviews;
  const [filter, setFilter] = useState<"" | Review["status"]>("");
  const list = useResource<Page<Review>>(`/reviews/?page_size=50${filter ? `&status=${filter}` : ""}`);
  const summary = useResource<Summary>("/reviews/summary/");
  const reload = () => {
    list.reload();
    summary.reload();
  };

  return (
    <>
      <PageHeader title={r.title} />
      <div className="mb-4 grid gap-4 md:grid-cols-[1fr_2fr]">
        <Card>
          <p className="text-sm text-zinc-500">{r.average}</p>
          {summary.data?.average ? (
            <p className="flex items-center gap-2">
              <span className="text-3xl font-semibold">{summary.data.average.toFixed(1)}</span>
              <Stars rating={summary.data.average} className="text-xl" />
            </p>
          ) : (
            <p className="text-3xl font-semibold">-</p>
          )}
          <p className="text-sm text-zinc-500">{fill(r.count, { n: summary.data?.count ?? 0 })}</p>
        </Card>
        {isAdmin && <AutoPublish />}
      </div>
      <div className="mb-4 flex flex-wrap gap-1 text-sm">
        {(["", "pending", "published", "hidden"] as const).map((s) => (
          <button
            key={s}
            type="button"
            onClick={() => setFilter(s)}
            className={`rounded-md px-3 py-1.5 ${filter === s ? "bg-zinc-900 text-white" : "text-zinc-700 hover:bg-zinc-100"}`}
          >
            {s ? r.status[s] : r.all}
            {s === "pending" && summary.data?.pending ? ` (${summary.data.pending})` : ""}
          </button>
        ))}
      </div>
      {!list.data ? (
        <Loading />
      ) : list.data.results.length === 0 ? (
        <Empty>{r.empty}</Empty>
      ) : (
        <div className="flex flex-col gap-3">
          {list.data.results.map((rev) => (
            <ReviewCard key={`${rev.id}-${rev.status}-${rev.reply}`} review={rev} onChange={reload} />
          ))}
        </div>
      )}
    </>
  );
}

function AutoPublish() {
  const { t, request } = useAdmin();
  const { data, reload } = useResource<{ auto_publish: boolean }>("/feedback-settings/");
  if (!data) return <Card>{null}</Card>;
  return (
    <Card>
      <Checkbox
        label={t.reviews.autoPublish}
        checked={data.auto_publish}
        onChange={async (e) => {
          await request("/feedback-settings/", { method: "PATCH", body: { auto_publish: e.target.checked } });
          reload();
        }}
      />
      <p className="mt-1 text-sm text-zinc-500">{t.reviews.autoPublishHint}</p>
    </Card>
  );
}

function ReviewCard({ review, onChange }: { review: Review; onChange: () => void }) {
  const { t, request, lang, isAdmin } = useAdmin();
  const r = t.reviews;
  const [reply, setReply] = useState(review.reply);
  const [problem, setProblem] = useState<string | null>(null);

  async function act(path: string, body?: unknown, method: "POST" | "PATCH" = "POST") {
    setProblem(null);
    try {
      await request(`/reviews/${review.id}/${path}`, { method, body });
      onChange();
    } catch (err) {
      const e = apiErrors(err, t.auth.genericError);
      setProblem(Object.values(e.fields)[0] ?? e.general);
    }
  }

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Stars rating={review.rating} className="text-lg" />
          <p className="text-sm text-zinc-500">
            {review.customer_name || review.customer_phone} · {review.vehicle} · {r.booking} {review.reference} ·{" "}
            {formatDate(review.created_at, lang)}
          </p>
        </div>
        <Badge tone={TONE[review.status]}>{r.status[review.status]}</Badge>
      </div>
      {review.comment && <p className="mt-2 whitespace-pre-line">{review.comment}</p>}
      {problem && (
        <div className="mt-2">
          <Alert>{problem}</Alert>
        </div>
      )}
      {isAdmin && (
        <div className="mt-3 flex flex-col gap-2">
          <Textarea rows={2} maxLength={1000} placeholder={r.reply} value={reply} onChange={(e) => setReply(e.target.value)} />
          <div className="flex flex-wrap items-center gap-2">
            {reply !== review.reply && (
              <Button tone="secondary" onClick={() => void act("", { reply }, "PATCH")}>
                {r.saveReply}
              </Button>
            )}
            {review.status !== "published" &&
              (review.is_positive ? (
                <Button onClick={() => void act("publish/")}>{r.publish}</Button>
              ) : (
                <span className="text-xs text-zinc-500">{r.onlyPositive}</span>
              ))}
            {review.status !== "hidden" && (
              <Button tone="ghost" onClick={() => void act("hide/")}>
                {r.hide}
              </Button>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
