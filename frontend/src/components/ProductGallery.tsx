import { useState, useRef } from "react";
import { Trash, Plus, UploadCloud } from "lucide-react";
import type { ProductImage } from "../lib/api";
import { ImageContainer } from "./ImageContainer.tsx";

export function ProductGallery({
  images,
  title,
  aspect = "aspect-4/3",
  editable = false,
  onAdd,
  onRemove,
}: {
  images: ProductImage[];
  title: string;
  aspect?: string;
  editable?: boolean;
  onAdd?: (files: File[]) => void;
  onRemove?: (index: number) => void;
}) {
  const [active, setActive] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const currentActive = Math.min(active, Math.max(0, images.length - 1));
  const current = images[currentActive];

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    if (editable && onAdd && e.dataTransfer.files) {
      onAdd(Array.from(e.dataTransfer.files));
    }
  };

  if (images.length === 0 && editable) {
    return (
      <div
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        className={`flex ${aspect} w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-line bg-surface transition-colors hover:border-brand hover:bg-brand-tint/30 text-ink-soft`}
      >
        <UploadCloud className="size-8" />
        <span className="text-sm font-medium">
          Click or drag images to upload
        </span>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept="image/*"
          className="hidden"
          onChange={(e) =>
            e.target.files && onAdd?.(Array.from(e.target.files))
          }
        />
      </div>
    );
  }

  return (
    <div className="flex w-full min-w-0 flex-col gap-3">
      <div
        className={`group relative ${aspect} w-full overflow-hidden rounded-2xl border border-line`}
        onDragOver={(e) => e.preventDefault()}
        onDrop={handleDrop}
      >
        <ImageContainer
          src={current?.url}
          alt={title}
          className="rounded-2xl size-full animate-rise object-cover [animation-duration:0.35s]"
        />

        {editable && current && onRemove && (
          <button
            type="button"
            onClick={() => {
              onRemove(currentActive);
              setActive(Math.max(0, currentActive - 1));
            }}
            aria-label="Remove this photo"
            className="absolute right-3 top-3 cursor-pointer rounded-full bg-surface/80 p-2.5 text-ink opacity-0 shadow backdrop-blur transition-[transform,opacity] hover:scale-110 hover:text-flag group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100"
          >
            <Trash className="size-4" aria-hidden />
          </button>
        )}
      </div>

      {(images.length > 1 || editable) && (
        <div className="flex flex-wrap gap-2">
          {images.map((image, index) => (
            <button
              key={image.id}
              type="button"
              onClick={() => setActive(index)}
              aria-label={`Image ${index + 1} of ${images.length}`}
              aria-current={index === currentActive}
              className={`size-16 overflow-hidden rounded-xl border transition-[border-color,transform,box-shadow]
                duration-200 ease-soft hover:-translate-y-0.5 cursor-pointer ${
                  index === currentActive
                    ? "border-brand shadow-focus"
                    : "border-line hover:border-line-strong"
                }`}
            >
              <ImageContainer
                src={image.url}
                alt={title}
                className="size-full object-cover"
              />
            </button>
          ))}
          {editable && images.length < 5 && (
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              className="flex size-16 items-center justify-center rounded-xl border border-dashed border-line text-ink-soft hover:border-brand hover:text-brand-dark cursor-pointer"
            >
              <Plus className="size-6" />
            </button>
          )}
        </div>
      )}
      {editable && (
        <input
          ref={inputRef}
          type="file"
          multiple
          accept="image/*"
          className="hidden"
          onChange={(e) => {
            if (e.target.files) onAdd?.(Array.from(e.target.files));
            e.target.value = "";
          }}
        />
      )}
    </div>
  );
}
