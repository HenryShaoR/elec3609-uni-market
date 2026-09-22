import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Alert } from "../components/Alert";
import { BackLink } from "../components/BackLink";
import { Button } from "../components/Button";
import { Stars } from "../components/Stars";
import { ApiError, api } from "../lib/api";
import type { PublicProfile, Review } from "../lib/api";
import { useDocumentTitle } from "../lib/navigation";
import { joinedLabel } from "../lib/profile";
import { formatDate } from "../lib/product";

export function UserProfile() {
  const { username } = useParams();
  const [result, setResult] = useState<{
    username: string;
    member: PublicProfile | null;
    failure: string | null;
  } | null>(null);

  useEffect(() => {
    if (!username) return;
    const controller = new AbortController();
    api
      .publicProfile(username, controller.signal)
      .then((member) => setResult({ username, member, failure: null }))
      .catch((error) => {
        if (controller.signal.aborted) return;
        setResult({
          username,
          member: null,
          failure:
            error instanceof ApiError && error.status === 404
              ? "No member goes by that name."
              : "Could not load this profile.",
        });
      });
    return () => controller.abort();
  }, [username]);

  const fresh = result?.username === username ? result : null;
  const member = fresh?.member ?? null;
  const failure = fresh?.failure ?? null;

  useDocumentTitle(member ? `@${member.username}` : "Member");

  if (failure) {
    return (
      <main className="mx-auto flex max-w-2xl flex-col gap-4 px-5 py-8 sm:px-8">
        <BackLink />
        <Alert tone="error">{failure}</Alert>
        <Link to="/products" className="self-start">
          <Button variant="ghost">Browse the market</Button>
        </Link>
      </main>
    );
  }

  if (member === null) {
    return (
      <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
        <div className="h-28 animate-pulse rounded-2xl border border-line bg-surface" />
        <div className="h-40 animate-pulse rounded-2xl border border-line bg-surface" />
      </main>
    );
  }

  const named = member.display_name || member.username;

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-5 px-5 py-8 sm:px-8">
      <BackLink />

      <section className="flex animate-rise items-center gap-4 rounded-2xl border border-line bg-surface p-5">
        <span
          aria-hidden
          className="grid size-14 shrink-0 place-items-center rounded-full bg-brand-tint text-xl font-semibold text-brand-dark"
        >
          {named.charAt(0).toUpperCase()}
        </span>
        <div className="flex min-w-0 flex-col gap-1">
          <h1 className="truncate text-lg font-semibold tracking-tight text-ink">
            {named}
          </h1>
          <span className="text-sm text-ink-soft">
            @{member.username} · {joinedLabel(member.date_joined)}
          </span>
          <span className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs">
            <span className="text-ink-faint">
              {member.sold_count} {member.sold_count === 1 ? "item" : "items"}{" "}
              sold on UniMarket
            </span>
            <Link
              to={`/products?seller=${encodeURIComponent(member.username)}`}
              className="font-medium text-brand-dark underline underline-offset-4 transition-opacity duration-200 hover:opacity-70"
            >
              See their listings
            </Link>
          </span>
        </div>
      </section>

      <section className="flex animate-rise flex-col gap-4 rounded-2xl border border-line bg-surface p-5">
        {member.rating_average === null ? (
          <p className="text-sm leading-relaxed text-ink-soft">
            No ratings yet — {named} has not been rated by a buyer.
          </p>
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-2">
              <Stars score={member.rating_average} className="size-4" />
              <span className="text-lg font-semibold tabular-nums text-ink">
                {member.rating_average} / 5
              </span>
              <span className="text-sm text-ink-faint">
                · {member.rating_count}{" "}
                {member.rating_count === 1 ? "rating" : "ratings"}
              </span>
            </div>

            {member.reviews.length > 0 && (
              <ul className="flex flex-col divide-y divide-line">
                {member.reviews.map((review) => (
                  <ReviewRow key={review.id} review={review} />
                ))}
              </ul>
            )}
          </>
        )}
      </section>
    </main>
  );
}

function ReviewRow({ review }: { review: Review }) {
  return (
    <li className="flex flex-col gap-1 py-3 first:pt-1 last:pb-0">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <Stars score={review.score} className="size-3" />
        <span className="font-medium text-ink">
          {review.rater.display_name || review.rater.username}
        </span>
        <span className="text-ink-faint">{formatDate(review.created_at)}</span>
      </div>
      {review.comment && (
        <p className="text-sm leading-relaxed text-ink-soft">
          {review.comment}
        </p>
      )}
    </li>
  );
}
