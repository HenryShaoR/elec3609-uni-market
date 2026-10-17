import { ProductGallery } from "./ProductGallery";
import { CategoryChip } from "./CategoryChip";
import { ConditionMeter } from "./ConditionMeter";
import { formatMoney } from "../lib/product";
import type { ProductImage, Category } from "../lib/api";

export interface ReportedProductViewProps {
  product: {
    title: string;
    price: string | number;
    description?: string;
    condition?: any;
    category?: Category | { name: string; slug?: string } | string | null;
    images?: ProductImage[];
    cover?: string | null;
  };
  className?: string;
}

export function ReportedProductView({
  product,
  className = "",
}: ReportedProductViewProps) {
  const galleryImages: ProductImage[] =
    product.images && product.images.length > 0
      ? product.images
      : product.cover
        ? [
          {
            id: 0,
            image: product.cover,
            url: product.cover,
            position: 0,
          },
        ]
        : [];

  const categoryObj =
    product.category && typeof product.category === "object"
      ? product.category
      : null;

  return (
    <div className={`flex flex-col gap-5 ${className}`}>
      {/* Product Image Gallery */}
      <div className="shrink-0 w-full">
        <ProductGallery
          images={galleryImages}
          title={product.title}
          aspect="aspect-video"
        />
      </div>

      <div className="flex flex-col gap-3">
        {/* Title, Badge & Price */}
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-bold tracking-tight text-ink">
              {product.title}
            </h2>
          </div>
          <span className="text-2xl font-extrabold text-brand-dark tabular-nums">
            {formatMoney(product.price)}
          </span>
        </div>

        {/* Category & Condition */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {categoryObj && categoryObj.slug ? (
            <CategoryChip
              slug={categoryObj.slug}
              name={categoryObj.name}
            />
          ) : product.category ? (
            <span className="rounded-md border border-line px-2 py-0.5 text-xs text-ink-soft">
              {typeof product.category === "string"
                ? product.category
                : product.category.name}
            </span>
          ) : null}
          {product.condition && (
            <ConditionMeter condition={product.condition} />
          )}
        </div>

        {/* Full Description */}
        <section className="rounded-2xl border border-line bg-surface p-5 shadow-xs">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-ink-soft mb-2">
            Description
          </h3>
          <div className="text-sm leading-relaxed text-ink whitespace-pre-line">
            {product.description || (
              <span className="italic text-ink-faint">
                No description provided by seller.
              </span>
            )}
          </div>
        </section>
      </div>
    </div>
  );
}
