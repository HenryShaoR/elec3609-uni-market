import { useEffect, useState } from "react";
import type { RefObject } from "react";

interface Props {
  watch?: RefObject<HTMLElement | null>;
  fallbackThreshold?: number;
}

export function BackToTop({ watch, fallbackThreshold = 320 }: Props) {
  const [shown, setShown] = useState(false);

  useEffect(() => {
    const target = watch?.current;
    if (target) {
      const observer = new IntersectionObserver(
        ([entry]) => setShown(!entry.isIntersecting),
        { threshold: 0 },
      );
      observer.observe(target);
      return () => observer.disconnect();
    }

    const onScroll = () => setShown(window.scrollY > fallbackThreshold);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, [watch, fallbackThreshold]);

  function toTop() {
    const reduced = window.matchMedia(
      "(prefers-reduced-motion: reduce)",
    ).matches;
    window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
  }

  return (
    <button
      type="button"
      onClick={toTop}
      onMouseDown={(event) => event.preventDefault()}
      tabIndex={shown ? 0 : -1}
      aria-hidden={!shown}
      aria-label="Back to top"
      className={`group fixed top-1/2 z-20 flex h-28 w-11 -translate-y-1/2 flex-col
        items-center justify-center gap-1.5 rounded-2xl border border-line
        bg-surface text-ink-soft
        shadow-[0_10px_34px_-18px_rgb(0_0_0/0.5)]
        transition-[opacity,transform,border-color,color,box-shadow] duration-300 ease-soft
        hover:border-brand hover:text-brand-dark
        hover:shadow-[0_14px_38px_-18px_rgb(18_183_106/0.5)]
        right-2 sm:right-4 lg:right-[max(1rem,calc(50vw-36rem-3.5rem))]
        ${
          shown
            ? "pointer-events-auto translate-x-0 opacity-100"
            : "pointer-events-none translate-x-3 opacity-0"
        }`}
    >
      <svg
        viewBox="0 0 24 24"
        aria-hidden
        className="size-4.5 transition-transform duration-300 ease-soft group-hover:-translate-y-0.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M12 19V5M6 11l6-6 6 6" />
      </svg>
      <span className="text-[10px] font-medium tracking-wide uppercase">
        Top
      </span>
    </button>
  );
}
