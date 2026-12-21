"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { PublicReview } from "@/lib/api";
import type { Dictionary } from "@/lib/i18n";

import { Stars } from "./stars";

/** Customer reviews as a sliding carousel: swipe or scroll, arrows, dots, and slow autoplay
 *  that pauses on hover, on focus, and for people who prefer reduced motion. */
export function ReviewCarousel({ reviews, t }: { reviews: PublicReview[]; t: Dictionary }) {
  const track = useRef<HTMLDivElement>(null);
  const [page, setPage] = useState(0);
  const [pages, setPages] = useState(1);
  const [paused, setPaused] = useState(false);

  // How many "pages" the track has at the current width, and which one is showing.
  const measure = useCallback(() => {
    const el = track.current;
    if (!el) return;
    const n = Math.max(1, Math.round(el.scrollWidth / el.clientWidth));
    setPages(n);
    setPage(Math.min(n - 1, Math.round(el.scrollLeft / el.clientWidth)));
  }, []);

  useEffect(() => {
    measure();
    window.addEventListener("resize", measure);
    return () => window.removeEventListener("resize", measure);
  }, [measure]);

  const go = useCallback((to: number) => {
    const el = track.current;
    if (!el) return;
    const n = Math.max(1, Math.round(el.scrollWidth / el.clientWidth));
    const target = ((to % n) + n) % n; // wrap around at both ends
    el.scrollTo({ left: target * el.clientWidth, behavior: "smooth" });
  }, []);

  useEffect(() => {
    if (paused || pages < 2) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const id = setInterval(() => go(page + 1), 6000);
    return () => clearInterval(id);
  }, [paused, pages, page, go]);

  const arrow =
    "flex h-9 w-9 items-center justify-center rounded-full border border-zinc-200 bg-white text-zinc-700 shadow-sm hover:bg-zinc-50 disabled:opacity-40";

  return (
    <div
      role="region"
      aria-roledescription="carousel"
      aria-label={t.site.reviewsTitle}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}
    >
      <div
        ref={track}
        onScroll={measure}
        className="-mx-2 flex snap-x snap-mandatory overflow-x-auto scroll-smooth pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {reviews.map((r, i) => (
          <div
            key={r.id}
            className="w-full shrink-0 snap-start px-2 sm:w-1/2 lg:w-1/3"
            aria-roledescription="slide"
            aria-label={`${i + 1} / ${reviews.length}`}
          >
            <figure className="flex h-full flex-col gap-2 rounded-xl border border-zinc-200 bg-white p-5">
              <Stars rating={r.rating} />
              {r.comment && <blockquote className="whitespace-pre-line text-zinc-700">“{r.comment}”</blockquote>}
              <figcaption className="mt-auto text-sm text-zinc-500">
                {r.name || t.site.customer} · {r.vehicle}
              </figcaption>
              {r.reply && (
                <p className="rounded-lg bg-zinc-50 p-3 text-sm text-zinc-600">
                  <span className="font-medium">{t.site.replyFrom}</span> {r.reply}
                </p>
              )}
            </figure>
          </div>
        ))}
      </div>

      {pages > 1 && (
        <div className="mt-4 flex items-center justify-center gap-4">
          <button type="button" className={arrow} onClick={() => go(page - 1)} aria-label={t.site.reviewsPrev}>
            ‹
          </button>
          <div className="flex gap-2">
            {Array.from({ length: pages }, (_, i) => (
              <button
                key={i}
                type="button"
                onClick={() => go(i)}
                aria-label={`${i + 1} / ${pages}`}
                aria-current={i === page}
                className={`h-2.5 rounded-full transition-all ${i === page ? "brand-bg w-6" : "w-2.5 bg-zinc-300 hover:bg-zinc-400"}`}
              />
            ))}
          </div>
          <button type="button" className={arrow} onClick={() => go(page + 1)} aria-label={t.site.reviewsNext}>
            ›
          </button>
        </div>
      )}
    </div>
  );
}
