import { Link, useParams } from "react-router-dom";
import { Button } from "../components/Button";
import { Image } from "lucide-react";

export function ProductDetail() {
  const { id } = useParams();

  return (
    <>
      <main className="mx-auto flex max-w-3xl flex-col items-center px-5 py-20 text-center sm:px-8">
        <span
          aria-hidden
          className="mb-6 grid size-12 animate-pop place-items-center rounded-2xl border border-line bg-surface text-ink-faint"
        >
          <Image className="size-6" />
        </span>

        <h1 className="animate-rise text-2xl font-semibold tracking-tight text-ink">
          This page is not live yet
        </h1>
        <p className="mt-3 max-w-md animate-rise text-sm leading-relaxed text-ink-soft [animation-delay:0.06s]">
          The product detail page is still being built. Listing #{id} exists —
          browsing, searching and filtering all work in the meantime.
        </p>

        <div className="mt-8 flex animate-rise flex-wrap justify-center gap-3 [animation-delay:0.12s]">
          <Link to="/products">
            <Button>Back to browse</Button>
          </Link>
        </div>
      </main>
    </>
  );
}
