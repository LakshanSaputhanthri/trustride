export function Stars({ rating, className = "" }: { rating: number; className?: string }) {
  return (
    <span className={`brand-text tracking-tight ${className}`} aria-label={`${rating}/5`}>
      {"★".repeat(Math.round(rating))}
      <span className="text-zinc-300">{"★".repeat(5 - Math.round(rating))}</span>
    </span>
  );
}
