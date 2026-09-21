import { Link } from 'react-router-dom'
import { CategoryChip } from './CategoryChip'
import {
  CONDITION_LABELS,
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  formatMoney,
} from '../lib/product'
import type { ProductSummary } from '../lib/api'

export function ProductCard({ product, index }: { product: ProductSummary; index: number }) {
  const money = formatMoney(product.price)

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
        {product.status !== 'available' && (
          <span
            className={`absolute top-2.5 right-2.5 ${STATUS_BADGE} ${
              STATUS_STYLES[product.status] ?? ''
            }`}
          >
            {STATUS_LABELS[product.status] ?? product.status}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-1 p-3.5">
        <div className="flex items-baseline justify-between gap-2">
          <h3 className="truncate text-sm font-medium tracking-tight text-ink">
            {product.title}
          </h3>
          <span className="shrink-0 text-sm font-semibold tabular-nums text-ink">{money}</span>
        </div>

        <div className="mt-1 flex flex-wrap items-center gap-1.5">
          <CategoryChip slug={product.category.slug} name={product.category.name} />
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
  )
}
