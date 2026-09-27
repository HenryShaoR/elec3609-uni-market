import { ArrowLeft } from "lucide-react";
import { useNavigate } from "react-router-dom";

export function BackLink({ fallback = "/products" }: { fallback?: string }) {
  const navigate = useNavigate();

  return (
    <button
      type="button"
      onClick={() =>
        window.history.length > 1 ? navigate(-1) : navigate(fallback)
      }
      className="-ml-1 inline-flex w-fit items-center gap-1.5 rounded-lg px-1 py-0.5 text-sm
        text-ink-soft transition-colors duration-200 hover:text-ink cursor-pointer"
    >
      <ArrowLeft className="size-4" strokeWidth={2} aria-hidden />
      Back
    </button>
  );
}
