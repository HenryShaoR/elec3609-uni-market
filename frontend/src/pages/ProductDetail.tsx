import { useEffect, useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useParams,
} from "react-router-dom";
import { ChevronRight, CircleAlert, Heart } from "lucide-react";
import { Alert } from "../components/Alert";
import { Button } from "../components/Button";
import { CategoryChip } from "../components/CategoryChip";
import { ConditionMeter } from "../components/ConditionMeter";
import { ProductGallery } from "../components/ProductGallery";
import { Select } from "../components/Select";
import { REPORT_REASONS } from "../lib/report";
import { Stars } from "../components/Stars";
import { Toast } from "../components/Toast";
import { useBadges } from "../lib/badges";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import { joinedLabel } from "../lib/profile";
import { ApiError, api } from "../lib/api";
import type { Product, User } from "../lib/api";
import {
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  formatDate,
  formatMoney,
} from "../lib/product";

const STATUS_OPTIONS = [
  { value: "available", label: "Available" },
  { value: "reserved", label: "Reserved" },
  { value: "sold", label: "Sold" },
];

export function ProductDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { refresh: refreshBadges } = useBadges();

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();
  const [product, setProduct] = useState<Product | null>(null);
  const [failure, setFailure] = useState<{
    message: string;
    status: number;
  } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const [reporting, setReporting] = useState(false);
  const [reported, setReported] = useState<string | null>(null);
  const [reportFading, setReportFading] = useState(false);
  const [reportReason, setReportReason] = useState(REPORT_REASONS[0].value);
  const [reportDetail, setReportDetail] = useState("");
  const [reportProblem, setReportProblem] = useState<string | null>(null);
  const [reportBusy, setReportBusy] = useState(false);

  useEffect(() => {
    if (!reported) return;
    const fade = window.setTimeout(() => setReportFading(true), 5000);
    const clear = window.setTimeout(() => {
      setReported(null);
      setReportFading(false);
    }, 5400);
    return () => {
      window.clearTimeout(fade);
      window.clearTimeout(clear);
    };
  }, [reported]);

  async function submitReport() {
    if (!product) return;
    setReportBusy(true);
    setReportProblem(null);
    try {
      await api.reportProduct({
        product_id: product.id,
        reason: reportReason,
        detail: reportDetail.trim(),
      });
      setReporting(false);
      setReportDetail("");
      setReportReason(REPORT_REASONS[0].value);
      setReportFading(false);
      setReported("Thanks for reporting. This listing will be reviewed.");
    } catch (error) {
      setReportProblem(
        error instanceof ApiError
          ? error.message
          : "Could not send that report.",
      );
    } finally {
      setReportBusy(false);
    }
  }
  const [savingToggle, setSavingToggle] = useState(false);

  useDocumentTitle(product?.title ?? null);

  useEffect(() => {
    if (!id) return;
    const controller = new AbortController();
    api
      .product(id, controller.signal)
      .then(setProduct)
      .catch((error) => {
        if (controller.signal.aborted) return;
        setFailure({
          message:
            error instanceof ApiError
              ? error.message
              : "Could not load this listing.",
          status: error instanceof ApiError ? error.status : 0,
        });
      });
    return () => controller.abort();
  }, [id]);

  async function changeStatus(next: string) {
    if (!product || next === product.status) return;
    setBusy(true);
    setNotice(null);
    try {
      setProduct(await api.updateProduct(product.id, { status: next }));
      setNotice(`Status changed to ${STATUS_LABELS[next] ?? next}.`);
    } catch (error) {
      setNotice(
        error instanceof ApiError
          ? error.message
          : "Could not change the status.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function toggleSaved() {
    if (!product) return;
    const next = !product.is_saved;
    setSavingToggle(true);
    setProduct({ ...product, is_saved: next });
    try {
      if (next) await api.saveProduct(product.id);
      else await api.unsaveProduct(product.id);
      refreshBadges();
    } catch (error) {
      setProduct({ ...product, is_saved: !next });
      setNotice(
        error instanceof ApiError
          ? error.message
          : "Could not update your wishlist.",
      );
    } finally {
      setSavingToggle(false);
    }
  }

  async function remove() {
    if (!product) return;
    setBusy(true);
    try {
      await api.deleteProduct(product.id);
      navigate("/products", { replace: true });
    } catch (error) {
      setNotice(
        error instanceof ApiError
          ? error.message
          : "Could not delete this listing.",
      );
      setConfirmingDelete(false);
    } finally {
      setBusy(false);
    }
  }

  if (failure) {
    const missing = failure.status === 404;
    return (
      <Shell>
        <div className="mx-auto max-w-lg py-20 text-center">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            {missing
              ? "This listing is no longer here"
              : "Could not load this listing"}
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-ink-soft">
            {missing
              ? "It may have been deleted by the seller, or the link may be wrong."
              : failure.message}
          </p>
          <Link to="/products" className="mt-7 inline-block">
            <Button>Back to browse</Button>
          </Link>
        </div>
      </Shell>
    );
  }

  if (!product) {
    return (
      <Shell>
        <div className="grid gap-8 py-2 lg:grid-cols-2">
          <div className="aspect-[4/3] animate-pulse rounded-2xl border border-line bg-surface" />
          <div className="flex flex-col gap-3">
            <div className="h-7 w-2/3 animate-pulse rounded-lg bg-surface" />
            <div className="h-9 w-28 animate-pulse rounded-lg bg-surface" />
            <div className="h-40 animate-pulse rounded-2xl bg-surface" />
          </div>
        </div>
      </Shell>
    );
  }

  const owner = product.is_mine;
  const guest = authLoaded && user === null;
  const sold = product.status === "sold";

  return (
    <Shell>
      <nav aria-label="Breadcrumb" className="mb-5 text-sm text-ink-soft">
        <Link
          to="/products"
          className="transition-colors duration-200 hover:text-ink"
        >
          Browse
        </Link>
        <span aria-hidden className="px-1.5 text-ink-faint">
          /
        </span>
        <Link
          to={`/products?category=${product.category.slug}`}
          className="transition-colors duration-200 hover:text-ink"
        >
          {product.category.name}
        </Link>
        <span aria-hidden className="px-1.5 text-ink-faint">
          /
        </span>
        <span className="text-ink">{product.title}</span>
      </nav>

      <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)]">
        <div className="flex animate-rise flex-col gap-5">
          <ProductGallery images={product.images} title={product.title} />

          <section className="rounded-2xl border border-line bg-surface p-5">
            <h2 className="text-sm font-semibold tracking-tight text-ink">
              Description
            </h2>
            <p className="mt-2 text-sm leading-relaxed whitespace-pre-line text-ink-soft">
              {product.description}
            </p>
            {product.tags.length > 0 && (
              <ul className="mt-4 flex flex-wrap gap-1.5">
                {product.tags.map((tag) => (
                  <li
                    key={tag.id}
                    className="rounded-md border border-line px-2 py-0.5 text-xs text-ink-soft"
                  >
                    {tag.name}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>

        <div className="stagger flex flex-col gap-4">
          <div>
            <div className="flex items-start justify-between gap-3">
              <h1 className="text-2xl leading-tight font-semibold tracking-tight text-ink">
                {product.title}
              </h1>
              {!owner && (
                <div className="flex shrink-0 gap-2 pt-0.5">
                  <IconAction
                    guest={guest}
                    label={
                      product.is_saved
                        ? "Remove from wishlist"
                        : "Save to wishlist"
                    }
                    hoverClass="hover:text-flag"
                    onClick={toggleSaved}
                    busy={savingToggle}
                    active={product.is_saved}
                  >
                    <Heart
                      className="size-5 transition-[fill] duration-200"
                      strokeWidth={1.8}
                      fill={product.is_saved ? "currentColor" : "none"}
                      aria-hidden
                    />
                  </IconAction>
                  <IconAction
                    guest={guest}
                    label="Report"
                    hoverClass="hover:text-ink"
                    active={reporting}
                    onClick={() => {
                      setReported(null);
                      setReporting((open) => !open);
                    }}
                  >
                    <CircleAlert
                      className="size-5"
                      strokeWidth={1.8}
                      aria-hidden
                    />
                  </IconAction>
                </div>
              )}
            </div>
            {reported && (
              <div
                className={`mt-3 transition-opacity duration-400 ease-swift ${
                  reportFading ? "opacity-0" : "opacity-100"
                }`}
              >
                <Alert tone="success">{reported}</Alert>
              </div>
            )}

            <div
              className={`grid transition-[grid-template-rows] duration-300 ease-swift ${
                reporting ? "grid-rows-[1fr]" : "grid-rows-[0fr]"
              }`}
            >
              <div className="overflow-hidden" inert={!reporting}>
                <section className="mt-3 flex flex-col gap-3 rounded-2xl border border-line bg-paper p-4">
                  <h3 className="text-sm font-semibold tracking-tight text-ink">
                    Report this listing
                  </h3>
                  {reportProblem && <Alert tone="error">{reportProblem}</Alert>}
                  <label className="flex flex-col gap-1.5">
                    <span className="text-xs font-medium text-ink-soft">
                      Reason
                    </span>
                    <Select
                      value={reportReason}
                      onChange={setReportReason}
                      options={REPORT_REASONS}
                      ariaLabel="Reason for reporting"
                    />
                  </label>
                  <label className="flex flex-col gap-1.5">
                    <span className="text-xs font-medium text-ink-soft">
                      What is wrong?{" "}
                      {reportReason === "other" ? "(required)" : "(optional)"}
                    </span>
                    <textarea
                      rows={3}
                      maxLength={500}
                      value={reportDetail}
                      onChange={(event) => setReportDetail(event.target.value)}
                      placeholder="Anything that helps an administrator judge it."
                      className="resize-none rounded-xl border border-line bg-surface px-3 py-2 text-sm text-ink transition-[border-color,box-shadow] duration-200 focus:border-brand focus:shadow-[0_0_0_3px_var(--color-brand-tint)] focus:outline-none"
                    />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="ghost"
                      onClick={() => setReporting(false)}
                      disabled={reportBusy}
                    >
                      Cancel
                    </Button>
                    <Button
                      variant="danger"
                      loading={reportBusy}
                      onClick={submitReport}
                    >
                      Send report
                    </Button>
                  </div>
                </section>
              </div>
            </div>

            <div className="mt-2.5 flex flex-wrap items-center gap-3">
              <span className="text-3xl font-semibold tabular-nums text-ink">
                {formatMoney(product.price, true)}
              </span>
              <span
                className={`${STATUS_BADGE} ${STATUS_STYLES[product.status] ?? ""}`}
              >
                {STATUS_LABELS[product.status] ?? product.status}
              </span>
            </div>
          </div>

          <dl className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-surface text-sm">
            <Row label="Category">
              <CategoryChip
                slug={product.category.slug}
                name={product.category.name}
              />
            </Row>
            <Row label="Condition">
              <ConditionMeter condition={product.condition} />
            </Row>
            <Row label="Listed">{formatDate(product.created_at)}</Row>
            <Row label="Trade methods">
              <span className="text-right">
                {product.allows_pickup && <>Face-to-face (campus pickup)</>}
                {product.allows_pickup && product.allows_delivery && <br />}
                {product.allows_delivery && (
                  <>
                    Delivery
                    {product.delivery_fee !== null &&
                      ` — fee ${formatMoney(product.delivery_fee, true)}`}
                  </>
                )}
              </span>
            </Row>
          </dl>

          <section className="rounded-2xl border border-line bg-surface p-4">
            <h2 className="text-xs font-semibold tracking-wide text-ink-faint uppercase">
              Seller
            </h2>

            <Link
              to={`/users/${encodeURIComponent(product.seller.username)}`}
              title={`View @${product.seller.username}'s profile`}
              className="group mt-2 -mx-2 flex items-center justify-between gap-3 rounded-xl px-2 py-1.5 transition-colors duration-200 hover:bg-paper"
            >
              <span className="min-w-0">
                <span className="block truncate text-sm font-medium text-ink">
                  {product.seller.display_name || product.seller.username}
                </span>
                <span className="block truncate text-xs text-ink-faint">
                  @{product.seller.username} ·{" "}
                  {joinedLabel(product.seller.date_joined)}
                </span>
              </span>
              <ChevronRight
                aria-hidden
                className="size-4 shrink-0 text-ink-faint transition-transform duration-200 ease-soft group-hover:translate-x-0.5 group-hover:text-brand-dark"
              />
            </Link>

            <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
              {product.seller.rating_average !== null ? (
                <>
                  <Stars score={product.seller.rating_average} />
                  <span className="font-medium tabular-nums text-ink">
                    {product.seller.rating_average.toFixed(1)} / 5
                  </span>
                  <span className="text-ink-faint">
                    · {product.seller.rating_count}{" "}
                    {product.seller.rating_count === 1 ? "rating" : "ratings"}
                  </span>
                </>
              ) : (
                <span className="text-ink-faint">No ratings yet</span>
              )}
            </div>

            <div className="mt-1.5 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-xs">
              <p className="text-ink-faint">
                {product.seller.sold_count}{" "}
                {product.seller.sold_count === 1 ? "item" : "items"} sold on
                UniMarket
              </p>
              <Link
                to={`/products?seller=${encodeURIComponent(product.seller.username)}`}
                className="font-medium text-brand-dark underline underline-offset-4 transition-opacity duration-200 hover:opacity-70"
              >
                See their listings
              </Link>
            </div>
          </section>

          {notice && <Alert tone="info">{notice}</Alert>}

          {owner ? (
            <section className="flex flex-col gap-3 rounded-2xl border border-line bg-surface p-4">
              <Alert tone="info">
                You created this listing, so buyer actions are replaced by
                management actions.
              </Alert>

              <label className="flex flex-col gap-1.5">
                <span className="text-xs font-medium text-ink-soft">
                  Change status
                </span>
                <Select
                  value={product.status}
                  onChange={changeStatus}
                  options={STATUS_OPTIONS}
                  ariaLabel="Change status"
                />
              </label>
              {sold && (
                <p className="text-xs leading-relaxed text-ink-faint">
                  A sold listing is locked — it can no longer be edited or
                  deleted.
                </p>
              )}

              <div className="flex flex-wrap gap-2">
                <Link to={`/products/${product.id}/edit`} className="flex-1">
                  <Button full disabled={sold}>
                    Edit listing
                  </Button>
                </Link>
                {confirmingDelete ? (
                  <>
                    <Button
                      variant="ghost"
                      onClick={() => setConfirmingDelete(false)}
                    >
                      Cancel
                    </Button>
                    <Button variant="danger" onClick={remove} loading={busy}>
                      Confirm delete
                    </Button>
                  </>
                ) : (
                  <Button
                    variant="danger"
                    disabled={sold}
                    onClick={() => setConfirmingDelete(true)}
                  >
                    Delete
                  </Button>
                )}
              </div>
            </section>
          ) : (
            <BuyerActions
              product={product}
              guest={guest}
              user={user}
              onStale={() =>
                api
                  .product(product.id)
                  .then(setProduct)
                  .catch(() => undefined)
              }
            />
          )}
        </div>
      </div>
    </Shell>
  );
}

function BuyerActions({
  product,
  guest,
  user,
  onStale,
}: {
  product: Product;
  guest: boolean;
  user: User | null;
  onStale: () => void;
}) {
  const navigate = useNavigate();
  const { refresh: refreshBadges } = useBadges();
  const back = loginPath(window.location.pathname);

  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [capped, setCapped] = useState<string | null>(null);

  const status = product.status;
  const available = status === "available";
  const canTrade = user !== null && user.can_trade;
  const holding = product.my_order;

  async function reserve() {
    setBusy(true);
    setProblem(null);
    try {
      const order = await api.reserveProduct(product.id);
      refreshBadges();
      navigate(`/orders/${order.number}`, { state: { justCreated: true } });
    } catch (error) {
      const limitReached =
        error instanceof ApiError &&
        error.fields.reason?.[0] === "limit_reached";
      if (limitReached) {
        setCapped(error.message);
      } else {
        setProblem(
          error instanceof ApiError
            ? error.message
            : "Could not reserve this listing.",
        );
        onStale();
      }
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-3">
      {capped && (
        <Toast
          message={capped}
          actionLabel="View orders"
          actionTo="/orders"
          onClose={() => setCapped(null)}
        />
      )}

      <div className="grid grid-cols-2 gap-2">
        {guest ? (
          <Action guest to={back} primary>
            Reserve &amp; pay
          </Action>
        ) : holding ? (
          <Link to={`/orders/${holding.number}`}>
            <Button full className="whitespace-nowrap">
              Proceed to payment
            </Button>
          </Link>
        ) : (
          <Button
            full
            loading={busy}
            disabled={!available || !canTrade}
            onClick={reserve}
            title={
              !available
                ? "This listing is not available right now."
                : canTrade
                  ? undefined
                  : "Verify your student email first."
            }
            className="whitespace-nowrap"
          >
            Reserve &amp; pay
          </Button>
        )}
        <Action guest={guest} to={back}>
          Contact seller
        </Action>
      </div>

      {problem && <Alert tone="error">{problem}</Alert>}

      {status === "reserved" &&
        (holding ? (
          <Alert tone="success">
            You reserved this item. Finish the payment to complete the order.
          </Alert>
        ) : (
          <Alert tone="info">
            This listing is locked while another buyer completes their payment.
          </Alert>
        ))}
      {status === "sold" && (
        <Alert tone="info">
          This item has been sold. Every buyer action except reporting is
          disabled.
        </Alert>
      )}

      {guest ? (
        <Alert tone="info">
          Reserving, messaging, saving and reporting need a student account.{" "}
          <Link to={back} className="font-medium underline underline-offset-4">
            Log in to continue
          </Link>
          .
        </Alert>
      ) : (
        <Alert tone="pending">
          Messaging and reporting are not built yet. Reserving holds the item
          for two hours so you can pay, and the heart at the top keeps it in
          your wishlist.
        </Alert>
      )}
    </section>
  );
}

function IconAction({
  children,
  guest,
  label,
  hoverClass,
  onClick,
  busy = false,
  active = false,
}: {
  children: React.ReactNode;
  guest: boolean;
  label: string;
  hoverClass: string;
  onClick?: () => void;
  busy?: boolean;
  active?: boolean;
}) {
  const shape =
    "grid size-11 shrink-0 place-items-center rounded-full border bg-surface " +
    "transition-[color,border-color,transform,box-shadow] duration-200 ease-soft " +
    "hover:-translate-y-0.5 hover:border-line-strong " +
    "disabled:cursor-not-allowed disabled:opacity-55 disabled:hover:translate-y-0 " +
    `active:scale-95 ${hoverClass} ` +
    (active ? "border-flag/40 text-flag" : "border-line text-ink-soft");

  const glyph = children;

  if (guest) {
    return (
      <Link
        to={loginPath(window.location.pathname)}
        aria-label={label}
        title={label}
        className={shape}
      >
        {glyph}
      </Link>
    );
  }
  if (!onClick) {
    return (
      <button
        type="button"
        disabled
        aria-label={label}
        title={`${label} — coming later`}
        className={shape}
      >
        {glyph}
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={busy}
      aria-pressed={active}
      aria-label={label}
      title={label}
      className={shape}
    >
      {glyph}
    </button>
  );
}

function Action({
  children,
  guest,
  to = "/login",
  primary = false,
  className = "",
}: {
  children: React.ReactNode;
  guest: boolean;
  to?: string;
  primary?: boolean;
  className?: string;
}) {
  if (guest) {
    return (
      <Link to={to} className={className}>
        <Button
          full
          variant={primary ? "primary" : "ghost"}
          className="whitespace-nowrap"
        >
          {children}
        </Button>
      </Link>
    );
  }
  return (
    <div className={className}>
      <Button
        full
        disabled
        variant={primary ? "primary" : "ghost"}
        title="Coming later"
        className="whitespace-nowrap"
      >
        {children}
      </Button>
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <>
      {" "}
      <main className="mx-auto max-w-6xl px-5 py-8 sm:px-8">{children}</main>
    </>
  );
}

function Row({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-3">
      <dt className="shrink-0 text-ink-soft">{label}</dt>
      <dd className="text-right font-medium text-ink">{children}</dd>
    </div>
  );
}
