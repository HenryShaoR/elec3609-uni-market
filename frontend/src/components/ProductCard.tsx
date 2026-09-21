import { Link } from "react-router-dom";
import { CategoryChip } from "./CategoryChip";
import type { ProductSummary } from "../lib/api";

const STATUS_STYLES: Record<string, string> = {
  available: "border-brand text-brand-dark",
  reserved: "border-dashed border-ink-faint text-ink-soft",
  sold: "border-ink-faint bg-ink-faint/15 text-ink-soft",
};

const CONDITION_LABELS: Record<string, string> = {
  new: "New",
  like_new: "Like new",
  good: "Good",
  fair: "Fair",
};

export function ProductCard({
  product,
  index,
}: {
  product: ProductSummary;
  index: number;
}) {
  const money = new Intl.NumberFormat("en-AU", {
    style: "currency",
    currency: "AUD",
    minimumFractionDigits: 0,
  }).format(Number(product.price));

  return (
    <article
      style={{ animationDelay: `${Math.min(index, 8) * 40}ms` }}
      className="group flex animate-rise flex-col overflow-hidden rounded-2xl border border-line
        bg-surface transition-[transform,border-color,box-shadow] duration-300 ease-soft
        hover:-translate-y-1 hover:border-line-strong
        hover:shadow-[0_18px_40px_-28px_rgb(0_0_0/0.45)]"
    >
      <div className="relative aspect-[4/3] overflow-hidden bg-linear-to-br from-line/70 to-paper">
        {product.cover && (
          <img
            src={product.cover}
            alt=""
            loading="lazy"
            className="size-full object-cover transition-transform duration-500 ease-soft group-hover:scale-[1.03]"
          />
        )}
        <span
          className={`absolute top-2.5 right-2.5 rounded-md border bg-surface px-1.5 py-0.5
            text-[10px] font-semibold ${STATUS_STYLES[product.status] ?? ""}`}
        >
          {product.status.charAt(0).toUpperCase() + product.status.slice(1)}
        </span>
      </div>

      <div className="flex flex-1 flex-col gap-1 p-3.5">
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="truncate text-sm font-medium tracking-tight text-ink">
            {product.title}
          </h3>
          <span className="shrink-0 text-sm font-semibold tabular-nums text-ink">
            {money}
          </span>
        </div>

        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <CategoryChip
            slug={product.category.slug}
            name={product.category.name}
          />
          <span className="text-xs text-ink-soft">
            {CONDITION_LABELS[product.condition] ?? product.condition}
          </span>
        </div>

        <p className="mt-0.5 truncate text-xs text-ink-faint">
          {product.seller.display_name || product.seller.username}
        </p>

        <Link
          to={`/products/${product.id}`}
          className="mt-3 inline-flex items-center justify-center rounded-lg border border-line
            px-3 py-2 text-xs font-medium text-ink transition-colors duration-200
            hover:border-brand hover:text-brand-dark"
        >
          View details
        </Link>
      </div>
    </article>
  );
}
