import { OrderCompletionTimer } from "../components/OrderCompletionTimer";
import { useEffect, useState } from "react";
import {
  Link,
  useNavigate,
  useOutletContext,
  useSearchParams,
} from "react-router-dom";
import { Package, ReceiptText } from "lucide-react";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { ApiError, api } from "../lib/api";
import type { Order, OrderCounts, OrderRole, User } from "../lib/api";
import { useBadges } from "../lib/badges";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import {
  ORDER_BADGE,
  ORDER_STATUS_STYLES,
  formatCountdown,
  useCountdown,
  useOrderUpdates,
} from "../lib/orders";
import { formatMoney } from "../lib/product";
import { ImageContainer } from "../components/ImageContainer.tsx";

const TABS: {
  key: OrderRole;
  label: string;
  title: string;
  empty: string;
  actionText: string;
  actionHref: string;
}[] = [
  {
    key: "buyer",
    label: "My orders",
    title: "No orders yet",
    empty:
      "Nothing reserved yet. Browse the market and hold an item for two hours.",
    actionText: "Browse listings",
    actionHref: "/products",
  },
  {
    key: "seller",
    label: "My products",
    title: "No reserved products",
    empty: "No one has reserved your listings yet.",
    actionText: "Post a listing",
    actionHref: "/products/new",
  },
];

export function Orders() {
  const orderUpdates = useOrderUpdates();
  const navigate = useNavigate();
  const { setOrders } = useBadges();

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();
  const [params, setParams] = useSearchParams();
  const tab: OrderRole = params.get("tab") === "products" ? "seller" : "buyer";

  function setTab(next: OrderRole) {
    const merged = new URLSearchParams(params);
    if (next === "seller") merged.set("tab", "products");
    else merged.delete("tab");
    setParams(merged, { replace: true });
  }
  const [data, setData] = useState<{ role: OrderRole; rows: Order[] } | null>(
    null,
  );
  const [problem, setProblem] = useState<string | null>(null);
  const [counts, setCounts] = useState<OrderCounts>({
    buyer: 0,
    seller: 0,
    count: 0,
  });

  useDocumentTitle("Orders");

  useEffect(() => {
    if (authLoaded && user === null) {
      navigate(loginPath("/orders"), { replace: true });
    }
  }, [authLoaded, user, navigate]);

  useEffect(() => {
    const controller = new AbortController();
    api
      .orders(tab, controller.signal)
      .then((rows) => {
        setData({ role: tab, rows });
        setProblem(null);
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        setData({ role: tab, rows: [] });
        if (error instanceof ApiError && error.status !== 403)
          setProblem(error.message);
      });
    return () => controller.abort();
  }, [tab, orderUpdates]);

  useEffect(() => {
    api
      .openOrderCount()
      .then((body) => {
        setCounts(body);
        setOrders(body.count);
      })
      .catch(() => undefined);
  }, [setOrders, data]);

  const loading = data === null || data.role !== tab;
  const rows = loading ? [] : data.rows;
  const active = TABS.find((entry) => entry.key === tab);

  return (
    <>
      <main className="mx-auto flex max-w-4xl flex-col gap-4 px-5 py-8 sm:px-8">
        <BackLink />

        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Orders
          </h1>
          <span className="text-sm tabular-nums text-ink-soft">
            {counts[tab]} awaiting payment
          </span>
        </div>

        <div
          role="tablist"
          aria-label="Order side"
          className="flex w-full gap-1 rounded-xl border border-line bg-surface p-1"
        >
          {TABS.map((entry) => (
            <button
              key={entry.key}
              role="tab"
              type="button"
              aria-selected={tab === entry.key}
              onClick={() => setTab(entry.key)}
              className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium cursor-pointer
                transition-[background-color,color,box-shadow] duration-200 ease-soft ${
                  tab === entry.key
                    ? "bg-brand-tint text-brand-dark shadow-xs"
                    : "text-ink-soft hover:text-ink"
                }`}
            >
              {entry.label}
            </button>
          ))}
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {loading ? (
          <ul className="flex flex-col gap-3">
            {[0, 1, 2].map((slot) => (
              <li
                key={slot}
                className="h-24 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </ul>
        ) : rows.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <div className="mx-auto mb-4 flex size-14 items-center justify-center rounded-2xl bg-paper text-ink-soft">
              {tab === "buyer" ? (
                <ReceiptText className="size-7" />
              ) : (
                <Package className="size-7" />
              )}
            </div>
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              {active?.title}
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              {active?.empty}
            </p>
            <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
              {active?.actionHref && (
                <Link to={active.actionHref}>
                  <Button>{active.actionText}</Button>
                </Link>
              )}
              {tab === "seller" && (
                <Link to="/products">
                  <Button variant="ghost">Browse market</Button>
                </Link>
              )}
            </div>
          </div>
        ) : (
          <ul className="stagger flex flex-col gap-3">
            {rows.map((order) => (
              <OrderRow key={order.id} order={order} />
            ))}
          </ul>
        )}
      </main>
    </>
  );
}

function OrderRow({ order }: { order: Order }) {
  const pending = order.status === "pending";
  const remaining = useCountdown(order.expires_at, pending);

  return (
    <li>
      <Link
        to={`/orders/${order.number}`}
        className="flex flex-wrap items-center gap-4 rounded-2xl border border-line bg-surface
          p-3 transition-[border-color,box-shadow,transform] duration-300 ease-soft
          hover:-translate-y-px hover:border-line-strong
          hover:shadow-lift"
      >
        <ImageContainer
          src={order.product.cover}
          alt={order.product.title}
          className="size-16 shrink-0 rounded-xl object-cover"
        />

        <div className="flex min-w-0 flex-1 flex-col gap-1">
          <span className="truncate text-sm font-medium text-ink">
            {order.product.title}
          </span>
          <span className="font-mono text-xs tracking-wide text-ink-faint">
            {order.number}
          </span>
          <span className="text-sm font-semibold text-ink">
            {formatMoney(order.total, true)}
          </span>
        </div>

        <div className="flex shrink-0 flex-col items-stretch gap-1">
          <span
            className={`${ORDER_BADGE} ${ORDER_STATUS_STYLES[order.status] ?? ""}`}
          >
            {order.status_label}
          </span>
          {pending && (
            <span className="text-center font-mono text-xs tabular-nums text-warn-dark">
              {formatCountdown(remaining)}
            </span>
          )}
          <OrderCompletionTimer order={order} compact />
        </div>
      </Link>
    </li>
  );
}
