import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, ApiError } from "../lib/api";
import type { Category, CatalogMeta } from "../lib/api";
import { Button } from "../components/Button";
import { Field } from "../components/Field";
import { Select } from "../components/Select";
import { Checkbox } from "../components/Checkbox";
import { Alert } from "../components/Alert";
import { useDocumentTitle } from "../lib/navigation";

export function EditListing() {
  const { id } = useParams();
  const isEditing = Boolean(id);
  useDocumentTitle(isEditing ? "Edit listing" : "New listing");
  const navigate = useNavigate();

  const [categories, setCategories] = useState<Category[]>([]);
  const [meta, setMeta] = useState<CatalogMeta | null>(null);

  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [price, setPrice] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [condition, setCondition] = useState("");
  const [allowsPickup, setAllowsPickup] = useState(true);
  const [allowsDelivery, setAllowsDelivery] = useState(false);
  const [deliveryFee, setDeliveryFee] = useState("");
  const [status, setStatus] = useState("available");

  const [errors, setErrors] = useState<Record<string, string[]>>({});
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    Promise.all([api.categories(), api.catalogMeta()]).then(([cats, metaData]) => {
      setCategories(cats);
      setCategoryId(String(cats[0].id));
      setMeta(metaData);
      setCondition(metaData.conditions[0].value);
      setStatus(metaData.statuses[0].value);
    });

    if (id) {
      api.product(id).then((product) => {
        setTitle(product.title);
        setDescription(product.description);
        setPrice(product.price);
        setCategoryId(String(product.category.id));
        setCondition(product.condition);
        setAllowsPickup(product.allows_pickup);
        setAllowsDelivery(product.allows_delivery);
        setDeliveryFee(product.delivery_fee || "");
        setStatus(product.status);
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
      status,
    };

    try {
      if (isEditing) {
        await api.updateProduct(id!, payload as any);
        navigate(`/products/${id}`);
      } else {
        const product = await api.createProduct(payload as any);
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

  const categoryOptions = categories.map((c) => ({ value: String(c.id), label: c.name }));
  const conditionOptions = meta?.conditions || [];
  const statusOptions = meta?.statuses || [];

  return (
    <main className="mx-auto max-w-2xl px-5 py-8 sm:px-8">
      <div className="mb-6 border-b border-line pb-4">
        <h1 className="text-2xl font-semibold text-ink">
          {isEditing ? "Edit listing" : "New listing"}
        </h1>
        {isEditing && <p className="mt-1 font-mono text-xs text-muted">Listing #{id}</p>}
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-6">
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
            className={`min-h-[100px] w-full rounded-xl border bg-surface px-3.5 py-2.5 text-sm text-ink placeholder:text-ink-faint outline-none transition-[border-color,box-shadow] duration-200 ease-soft ${errors.description ? "border-flag shadow-[0_0_0_3px_var(--color-flag-tint)]" : "border-line hover:border-line-strong focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)]"}`}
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
              <p className="mt-1 text-xs text-flag">{errors.category_id[0]}</p>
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

        <div className="flex flex-col gap-1.5">
          <label className="text-sm font-medium text-ink">Images</label>
          <div className="flex gap-2">
            <div className="flex h-20 w-24 items-center justify-center rounded-lg border border-dashed border-line bg-surface text-xs text-muted">
              + Add image
            </div>
          </div>
          <p className="text-xs text-muted">JPG or PNG, up to 5 images, 5 MB each. (Image upload to be implemented)</p>
        </div>

        <hr className="my-2 border-t border-line" />

        <div className="flex flex-col gap-3">
          <label className="text-sm font-medium text-ink">Trade methods offered</label>
          <div className="flex flex-col gap-2">
            <Checkbox
              label="Face-to-face — campus pickup"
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
            <p className="mt-1 text-xs text-flag">{errors.allows_pickup[0]}</p>
          )}

          <div className="mt-2 max-w-[200px]">
            <Field
              label="Delivery fee (optional)"
              type="number"
              step="0.01"
              min="0"
              value={deliveryFee}
              onChange={(e) => setDeliveryFee(e.target.value)}
              disabled={!allowsDelivery}
              placeholder={allowsDelivery ? "0.00" : "Only if delivery is offered"}
              errors={errors.delivery_fee}
            />
          </div>
          <p className="text-xs text-muted">Buyers pay price + delivery fee up front.</p>
        </div>

        <div className="max-w-[240px]">
          <div className="flex flex-col gap-1.5">
            <label className="text-sm font-medium text-ink">Product status</label>
            <Select
              options={statusOptions}
              value={status}
              onChange={setStatus}
            />
            <p className="text-xs text-muted">Available · Reserved · Sold</p>
            {errors.status && (
              <p className="mt-1 text-xs text-flag">{errors.status[0]}</p>
            )}
          </div>
        </div>

        <hr className="my-2 border-t border-line" />

        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" disabled={loading}>
            {loading ? "Saving..." : isEditing ? "Save changes" : "Publish listing"}
          </Button>
          <Link to={isEditing ? `/products/${id}` : "/products"}>
            <Button variant="ghost" type="button">Cancel</Button>
          </Link>
          {isEditing && (
            <Button
              variant="danger"
              type="button"
              className="ml-auto"
              onClick={async () => {
                if (confirm("Are you sure you want to delete this listing?")) {
                  try {
                    await api.deleteProduct(id!);
                    navigate("/products");
                  } catch (err) {
                    if (err instanceof ApiError) alert(err.message);
                  }
                }
              }}
            >
              Delete listing
            </Button>
          )}
        </div>
      </form>
    </main>
  );
}
