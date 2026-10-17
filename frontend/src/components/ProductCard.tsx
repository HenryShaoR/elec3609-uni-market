import { Link } from "react-router-dom";
import { CategoryChip } from "./CategoryChip";
import { ConditionMeter } from "./ConditionMeter";
import type { ProductSummary } from "../lib/api";
import { STATUS_LABELS, STATUS_STYLES, formatMoney } from "../lib/product";
import { ImageContainer } from "./ImageContainer.tsx";

function ProductCard({
  product,
  index,
}: {
  product: ProductSummary;
  index: number;
}) {
  const money = formatMoney(product.price);

  return (
    <Link
      to={`/products/${product.id}`}
      style={{ animationDelay: `${Math.min(index, 8) * 40}ms` }}
      className="group flex animate-rise flex-col overflow-hidden rounded-2xl border border-line
        bg-surface transition-[transform,border-color,box-shadow] duration-300 ease-soft
        hover:-translate-y-1 hover:border-line-strong
        hover:shadow-lift"
    >
      <div className="relative aspect-square overflow-hidden">
        <div className="size-full transition-transform duration-500 ease-soft group-hover:scale-[1.04]">
          <ImageContainer src={product.cover} alt="" className="size-full" />
        </div>
        <span
          className={`absolute top-2.5 right-2.5 rounded-md border px-1.5 py-0.5
            text-[11px] font-semibold ${STATUS_STYLES[product.status] ?? ""}`}
        >
          {STATUS_LABELS[product.status] ?? product.status}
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
          <ConditionMeter condition={product.condition} />
        </div>

        <p className="mt-0.5 truncate text-xs text-ink-faint">
          {product.seller.display_name || product.seller.username}
        </p>
      </div>
    </Link>
  );
}

export default ProductCard;
