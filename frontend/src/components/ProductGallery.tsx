import { useState } from "react";
import type { ProductImage } from "../lib/api";

export function ProductGallery({
  images,
  title,
}: {
  images: ProductImage[];
  title: string;
}) {
  const [active, setActive] = useState(0);
  const current = images[active];

  return (
    <div className="flex flex-col gap-3">
      <div className="aspect-[4/3] overflow-hidden rounded-2xl border border-line bg-linear-to-br from-line/70 to-paper">
        {current && (
          <img
            key={current.id}
            src={current.image}
            alt={title}
            className="size-full animate-rise object-cover [animation-duration:0.35s]"
          />
        )}
      </div>

      {images.length > 1 && (
        <div className="flex flex-wrap gap-2">
          {images.map((image, index) => (
            <button
              key={image.id}
              type="button"
              onClick={() => setActive(index)}
              aria-label={`Image ${index + 1} of ${images.length}`}
              aria-current={index === active}
              className={`size-16 overflow-hidden rounded-xl border transition-[border-color,transform,box-shadow]
                duration-200 ease-soft hover:-translate-y-0.5 ${
                  index === active
                    ? "border-brand shadow-[0_0_0_3px_var(--color-brand-tint)]"
                    : "border-line hover:border-line-strong"
                }`}
            >
              <img
                src={image.image}
                alt=""
                className="size-full object-cover"
              />
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
