import { useEffect, useState } from "react";
import { Link, useNavigate, useOutletContext } from "react-router-dom";
import { Check } from "lucide-react";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { CategoryChip } from "../components/CategoryChip";
import { ConditionMeter } from "../components/ConditionMeter";
import { Checkbox } from "../components/Checkbox";
import { ApiError, api } from "../lib/api";
import type { SavedEntry, User } from "../lib/api";
import { useBadges } from "../lib/badges";
import { loginPath, useDocumentTitle } from "../lib/navigation";
import {
  STATUS_BADGE,
  STATUS_LABELS,
  STATUS_STYLES,
  formatMoney,
} from "../lib/product";
import { ImagePlaceholder } from "../components/ImagePlaceholder.tsx";

export function Saved() {
  const navigate = useNavigate();
  const { setSaved, refresh } = useBadges();

  const { user, loaded: authLoaded } = useOutletContext<{
    user: User | null;
    loaded: boolean;
  }>();

  useDocumentTitle("Wishlist");

  const [entries, setEntries] = useState<SavedEntry[] | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [selecting, setSelecting] = useState(false);
  const [chosen, setChosen] = useState<Set<number>>(new Set());
  const [pendingRow, setPendingRow] = useState<number | null>(null);
  const [confirmingBulk, setConfirmingBulk] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (authLoaded && user === null) {
      navigate(loginPath("/saved"), { replace: true });
    }
  }, [authLoaded, user, navigate]);

  useEffect(() => {
    api
      .saved()
      .then((rows) => {
        setEntries(rows);
        setSaved(rows.length);
      })
      .catch((error) => {
        setEntries([]);
        if (error instanceof ApiError && error.status !== 403)
          setProblem(error.message);
      });
  }, [setSaved]);

  function drop(ids: number[]) {
    setEntries((rows) => {
      const next = (rows ?? []).filter((row) => !ids.includes(row.product.id));
      setSaved(next.length);
      return next;
    });
    setChosen((current) => {
      const next = new Set(current);
      ids.forEach((productId) => next.delete(productId));
      return next;
    });
  }

  async function removeOne(productId: number) {
    setBusy(true);
    try {
      await api.unsaveProduct(productId);
      drop([productId]);
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.message
          : "Could not remove that item.",
      );
      refresh();
    } finally {
      setBusy(false);
      setPendingRow(null);
    }
  }

  async function removeChosen() {
    const ids = [...chosen];
    setBusy(true);
    try {
      await api.bulkUnsave(ids);
      drop(ids);
      setConfirmingBulk(false);
      setSelecting(false);
    } catch (error) {
      setProblem(
        error instanceof ApiError
          ? error.message
          : "Could not remove those items.",
      );
      refresh();
    } finally {
      setBusy(false);
    }
  }

  function toggle(productId: number) {
    setChosen((current) => {
      const next = new Set(current);
      if (next.has(productId)) next.delete(productId);
      else next.add(productId);
      return next;
    });
  }

  function leaveSelection() {
    setSelecting(false);
    setChosen(new Set());
    setConfirmingBulk(false);
  }

  const rows = entries ?? [];
  const allChosen = rows.length > 0 && chosen.size === rows.length;

  return (
    <>
      <main className="mx-auto flex max-w-4xl flex-col gap-4 px-5 py-8 sm:px-8">
        <BackLink />

        <div className="flex items-center justify-between gap-3">
          <h1 className="text-2xl font-semibold tracking-tight text-ink">
            Wishlist
          </h1>

          <div className="relative flex min-h-9 items-center justify-end">
            <div
              className={`absolute right-0 flex items-center gap-3 whitespace-nowrap
                transition-[opacity,transform] duration-150 ease-soft ${
                  selecting
                    ? "pointer-events-none -translate-x-2 opacity-0"
                    : "translate-x-0 opacity-100 delay-150"
                }`}
            >
              <span className="text-sm tabular-nums text-ink-soft">
                {rows.length} {rows.length === 1 ? "item" : "items"}
              </span>
              {rows.length > 0 && (
                <Button variant="ghost" onClick={() => setSelecting(true)}>
                  Select
                </Button>
              )}
            </div>

            <div
              aria-hidden={!selecting}
              className={`grid transition-[grid-template-columns] duration-400 ease-soft ${
                selecting ? "grid-cols-[1fr]" : "grid-cols-[0fr]"
              }`}
            >
              <div className="-m-1.5 overflow-hidden p-1.5">
                <div
                  className={`flex items-center gap-2 pl-1 whitespace-nowrap
                    transition-opacity duration-200 ease-soft ${
                      selecting ? "opacity-100 delay-150" : "opacity-0"
                    }`}
                >
                  <Checkbox
                    checked={allChosen}
                    indeterminate={chosen.size > 0 && !allChosen}
                    onChange={(checked) =>
                      setChosen(
                        checked
                          ? new Set(rows.map((row) => row.product.id))
                          : new Set(),
                      )
                    }
                    label="Select all items"
                  />
                  <span className="mr-1 text-sm tabular-nums text-ink-soft">
                    {chosen.size} selected
                  </span>
                  {confirmingBulk ? (
                    <>
                      <Button
                        variant="ghost"
                        onClick={() => setConfirmingBulk(false)}
                      >
                        Cancel
                      </Button>
                      <Button
                        variant="danger"
                        loading={busy}
                        onClick={removeChosen}
                      >
                        Remove {chosen.size}
                      </Button>
                    </>
                  ) : (
                    <>
                      <Button variant="ghost" onClick={leaveSelection}>
                        Done
                      </Button>
                      <Button
                        variant="danger"
                        disabled={chosen.size === 0}
                        onClick={() => setConfirmingBulk(true)}
                      >
                        Remove
                      </Button>
                    </>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>

        {problem && <Alert tone="error">{problem}</Alert>}

        {entries === null ? (
          <div className="flex flex-col gap-3">
            {Array.from({ length: 3 }).map((_, index) => (
              <div
                key={index}
                className="h-28 animate-pulse rounded-2xl border border-line bg-surface"
              />
            ))}
          </div>
        ) : rows.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-line-strong bg-surface px-6 py-16 text-center">
            <h2 className="text-lg font-semibold tracking-tight text-ink">
              Nothing saved yet
            </h2>
            <p className="mx-auto mt-2 max-w-sm text-sm leading-relaxed text-ink-soft">
              Tap the heart on any listing to keep it here. Saved items show
              their live status, so you will see when one gets reserved or sold.
            </p>
            <Link to="/products" className="mt-5 inline-block">
              <Button>Browse listings</Button>
            </Link>
          </div>
        ) : (
          <ul className="stagger flex flex-col gap-3">
            {rows.map((entry, index) => {
              const product = entry.product;
              const picked = chosen.has(product.id);
              const delayMs = Math.min(index, 8) * 25;
              const delay = `${delayMs}ms`;
              return (
                <li key={entry.id} className="flex items-stretch">
                  <div
                    className={`flex flex-1 flex-wrap items-center gap-4 rounded-2xl border
                      bg-surface p-3 transition-[border-color,box-shadow] duration-300 ease-soft ${
                        picked
                          ? "border-brand"
                          : "border-line hover:border-line-strong"
                      }`}
                  >
                    <Link
                      to={`/products/${product.id}`}
                      className="aspect-4/3 w-24 shrink-0 overflow-hidden rounded-xl"
                    >
                      {product.cover ? (
                        <img
                          src={product.cover}
                          alt=""
                          className="size-full object-cover"
                        />
                      ) : (
                        <ImagePlaceholder className="rounded-xl aspect-4/3 w-24" />
                      )}
                    </Link>

                    <div className="min-w-40 flex-1">
                      <Link
                        to={`/products/${product.id}`}
                        className="text-sm font-medium tracking-tight text-ink
                        transition-colors duration-200 hover:text-brand-dark"
                      >
                        {product.title}
                      </Link>
                      <p className="mt-0.5 text-base font-semibold tabular-nums text-ink">
                        {formatMoney(product.price, true)}
                      </p>
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5 text-xs text-ink-soft">
                        <CategoryChip
                          slug={product.category.slug}
                          name={product.category.name}
                        />
                        <ConditionMeter condition={product.condition} />
                        <span className="text-ink-faint">
                          ·{" "}
                          {product.seller.display_name ||
                            product.seller.username}
                        </span>
                      </div>
                    </div>

                    <span
                      className={`shrink-0 ${STATUS_BADGE} ${STATUS_STYLES[product.status] ?? ""}`}
                    >
                      {STATUS_LABELS[product.status] ?? product.status}
                    </span>

                    <div
                      className={`wipe-left relative h-13 shrink-0 overflow-hidden
                        transition-[width] duration-400 ease-soft ${
                          selecting ? "w-0" : "w-47"
                        }`}
                      style={{ transitionDelay: delay }}
                    >
                      <div
                        className={`absolute top-1/2 right-0 flex -translate-y-1/2 gap-2
                          whitespace-nowrap transition-opacity ease-soft ${
                            selecting
                              ? "opacity-0 duration-150"
                              : "opacity-100 duration-200"
                          }`}
                        style={{
                          transitionDelay: selecting
                            ? delay
                            : `${delayMs + 200}ms`,
                        }}
                      >
                        {pendingRow === product.id ? (
                          <>
                            <Button
                              variant="ghost"
                              onClick={() => setPendingRow(null)}
                            >
                              Cancel
                            </Button>
                            <Button
                              variant="danger"
                              loading={busy}
                              onClick={() => removeOne(product.id)}
                            >
                              Confirm
                            </Button>
                          </>
                        ) : (
                          <>
                            <Link to={`/products/${product.id}`}>
                              <Button variant="ghost">View</Button>
                            </Link>
                            <Button
                              variant="danger"
                              onClick={() => setPendingRow(product.id)}
                            >
                              Remove
                            </Button>
                          </>
                        )}
                      </div>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => toggle(product.id)}
                    tabIndex={selecting ? 0 : -1}
                    aria-hidden={!selecting}
                    aria-pressed={picked}
                    aria-label={`Select ${product.title}`}
                    style={{ transitionDelay: delay }}
                    className={`grid shrink-0 place-items-center overflow-hidden rounded-2xl border
                      transition-[width,margin,opacity,border-color,background-color]
                      duration-400 ease-soft ${
                        selecting
                          ? "ml-3 w-14 opacity-100"
                          : "pointer-events-none ml-0 w-0 border-transparent opacity-0"
                      } ${picked ? "border-brand bg-brand-tint" : "border-line bg-surface"}`}
                  >
                    <span
                      aria-hidden
                      className={`grid size-5 place-items-center rounded-md border
                        transition-[background-color,border-color,transform] duration-200 ease-soft ${
                          picked
                            ? "scale-100 border-brand bg-brand text-white"
                            : "scale-95 border-line-strong bg-surface text-transparent"
                        }`}
                    >
                      <Check className="size-4" strokeWidth={3} />
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </main>
    </>
  );
}
