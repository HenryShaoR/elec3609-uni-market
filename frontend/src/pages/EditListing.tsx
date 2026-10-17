import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import type { Category, CatalogMeta, ProductImage } from "../lib/api";
import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Select } from "../components/Select";
import { Checkbox } from "../components/Checkbox";
import { Alert } from "../components/Alert";
import { ProductGallery } from "../components/ProductGallery";
import { TagInput } from "../components/TagInput";
import { useDocumentTitle } from "../lib/navigation";
import { compressImage } from "../lib/image";

export function EditListing() {
  const { id } = useParams();
  const isEditing = Boolean(id);
  useDocumentTitle(isEditing ? "Edit listing" : "New listing");
  const navigate = useNavigate();

  const [categories, setCategories] = useState<Category[]>([]);
  const [meta, setMeta] = useState<CatalogMeta | null>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [tags, setTags] = useState<string[]>([]);
  const [price, setPrice] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [condition, setCondition] = useState("");
  const [allowsPickup, setAllowsPickup] = useState(true);
  const [allowsDelivery, setAllowsDelivery] = useState(false);
  const [deliveryFee, setDeliveryFee] = useState("");
  const [images, setImages] = useState<ProductImage[]>([]);
  const [originalImages, setOriginalImages] = useState<ProductImage[]>([]);

  const [errors, setErrors] = useState<Record<string, string[]>>({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    Promise.all([api.categories(), api.catalogMeta()]).then(
      ([cats, metaData]) => {
        setCategories(cats);
        setCategoryId(String(cats[0].id));
        setMeta(metaData);
        setCondition(metaData.conditions[0].value);
      },
    );

    if (id) {
      api.product(id).then((product) => {
        setTitle(product.title);
        setDescription(product.description);
        setTags((product.tags || []).map((t) => t.name));
        setPrice(product.price);
        setCategoryId(String(product.category.id));
        setCondition(product.condition);
        setAllowsPickup(product.allows_pickup);
        setAllowsDelivery(product.allows_delivery);
        setDeliveryFee(product.delivery_fee || "");
        setImages(product.images);
        setOriginalImages(product.images);
      });
    }
  }, [id]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setErrors({});
    setLoading(true);

    const payload = {
      title,
      description,
      price,
      category_id: Number(categoryId),
      condition,
      allows_pickup: allowsPickup,
      allows_delivery: allowsDelivery,
      delivery_fee: allowsDelivery ? deliveryFee : null,
      status: "available",
    };

    try {
      const imagesToUpload = images.filter((img) => img.file);
      const unchangedImages = images.filter((img) => !img.file);
      const removedImages = originalImages.filter(
        (orig) => !images.find((img) => img.id === orig.id),
      );

      console.log("Uploading:", imagesToUpload);
      console.log("Unchanged:", unchangedImages);
      console.log("Removed:", removedImages);

      const processedImages = await Promise.all(
        images.map(async (img, index) => {
          if (img.file) {
            const compressed = await compressImage(img.file);
            const { url, key } = await api.getPresignedUrl(
              compressed.name,
              compressed.type,
            );

            const uploadRes = await fetch(url, {
              method: "PUT",
              body: compressed,
              headers: { "Content-Type": compressed.type },
            });

            if (!uploadRes.ok) {
              throw new Error(
                `Failed to upload to S3: ${uploadRes.statusText}`,
              );
            }

            return { image: key, position: index };
          }
          return { image: img.image, position: index };
        }),
      );

      await Promise.all(
        removedImages.map((img) =>
          api.deleteImage(img.image).catch(console.error),
        ),
      );

      const finalPayload = {
        ...payload,
        tags,
        images: processedImages as ProductImage[],
      };

      if (isEditing) {
        await api.updateProduct(id!, finalPayload);
        navigate(`/products/${id}`);
      } else {
        const product = await api.createProduct(finalPayload);
        navigate(`/products/${product.id}`);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fields);
      }
    } finally {
      setLoading(false);
    }
  }

  const categoryOptions = categories.map((c) => ({
    value: String(c.id),
    label: c.name,
  }));
  const conditionOptions = meta?.conditions || [];

  return (
    <main className="mx-auto max-w-6xl px-5 pt-8 pb-28 sm:px-8">
      <div className="mb-6 border-b border-line pb-4">
        <h1 className="text-2xl font-semibold text-ink">
          {isEditing ? "Edit listing" : "New listing"}
        </h1>
      </div>

      <form
        onSubmit={handleSubmit}
        className="grid grid-cols-1 lg:grid-cols-[4fr_3fr] gap-8"
      >
        {/* Left column: Images */}
        <div className="flex flex-col gap-1.5">
          <label className="text-sm font-medium text-ink">Images</label>
          <ProductGallery
            title={title || "Listing image"}
            images={images}
            editable
            onAdd={(files) => {
              const newImages: Array<ProductImage> = files.map((file, i) => ({
                id: Math.max(0, ...images.map((img) => img.id)) + i + 1,
                image: "",
                url: URL.createObjectURL(file),
                position: images.length + i,
                file,
              }));
              setImages((prev) => [...prev, ...newImages].slice(0, 5));
            }}
            onRemove={(index) => {
              setImages((prev) => prev.filter((_, i) => i !== index));
            }}
          />
        </div>

        {/* Right column: Form fields */}
        <div className="flex flex-col gap-6">
          {errors.detail && (
            <Alert tone="error">
              <span className="mr-2 rounded-md bg-flag px-1.5 py-0.5 text-[10px] font-bold tracking-widest text-white uppercase">
                Error
              </span>
              {errors.detail[0]}
            </Alert>
          )}

          <Field
            label="Title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="e.g. Casio FX-991 scientific calculator"
            errors={errors.title}
          />

          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-ink">Description</label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Condition, edition, faults, pickup area..."
              className={`min-h-25 w-full rounded-xl border bg-surface px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint outline-none transition-[border-color,box-shadow] duration-200 ease-soft ${errors.description ? "border-flag shadow-[0_0_0_3px_var(--color-flag-tint)]" : "border-line hover:border-line-strong focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)]"}`}
            />
            {errors.description && (
              <ul className="mt-1 flex flex-col gap-0.5 text-xs text-flag">
                {errors.description.map((msg, i) => (
                  <li key={i}>{msg}</li>
                ))}
              </ul>
            )}
          </div>

          <div className="grid grid-cols-1 gap-6 sm:grid-cols-3">
            <Field
              label="Price (A$)"
              type="number"
              step="0.01"
              min="0"
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              placeholder="0.00"
              errors={errors.price}
            />
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-medium text-ink">Category</label>
              <Select
                options={categoryOptions}
                value={categoryId}
                onChange={setCategoryId}
                placeholder="Select..."
              />
              {errors.category_id && (
                <p className="mt-1 text-xs text-flag">
                  {errors.category_id[0]}
                </p>
              )}
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-sm font-medium text-ink">Condition</label>
              <Select
                options={conditionOptions}
                value={condition}
                onChange={setCondition}
                placeholder="Select..."
              />
              {errors.condition && (
                <p className="mt-1 text-xs text-flag">{errors.condition[0]}</p>
              )}
            </div>
          </div>

          <TagInput
            tags={tags}
            onChange={setTags}
            errors={errors.tags || errors.tag_names}
          />

          <hr className="my-2 border-t border-line" />

          {/* Trade methods and Delivery fee in 2 columns */}
          <div className="grid grid-cols-2 gap-6">
            <div className="flex flex-col gap-3">
              <label className="text-sm font-medium text-ink">
                Trade methods offered
              </label>
              <div className="flex flex-col gap-2">
                <Checkbox
                  label="Face-to-face"
                  checked={allowsPickup}
                  onChange={setAllowsPickup}
                  hideLabel={false}
                />
                <Checkbox
                  label="Delivery"
                  checked={allowsDelivery}
                  onChange={setAllowsDelivery}
                  hideLabel={false}
                />
              </div>
              {errors.allows_pickup && (
                <p className="mt-1 text-xs text-flag">
                  {errors.allows_pickup[0]}
                </p>
              )}
            </div>

            <div className="flex flex-col gap-3">
              {allowsDelivery && (
                <Field
                  label="Delivery fee"
                  type="number"
                  step="0.01"
                  min="0"
                  value={deliveryFee}
                  onChange={(e) => setDeliveryFee(e.target.value)}
                  disabled={!allowsDelivery}
                  placeholder="0.00"
                  errors={errors.delivery_fee}
                />
              )}
            </div>
          </div>
        </div>

        {/* Fixed Footer Actions */}
        <div className="fixed bottom-0 left-0 right-0 z-10 border-t border-line p-4 backdrop-blur-md">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-3 px-1 sm:px-4">
            <Link to={isEditing ? `/products/${id}` : "/products"}>
              <Button variant="ghost" type="button">
                Cancel
              </Button>
            </Link>
            <Button type="submit" disabled={loading}>
              {loading
                ? "Saving..."
                : isEditing
                  ? "Save changes"
                  : "Publish listing"}
            </Button>
          </div>
        </div>
      </form>
    </main>
  );
}
