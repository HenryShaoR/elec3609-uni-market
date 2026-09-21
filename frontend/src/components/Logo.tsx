import { Undo2 } from "lucide-react";

export function Logo({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-2 font-semibold tracking-tight ${className}`}
    >
      <span
        aria-hidden
        className="grid size-7 place-items-center rounded-lg bg-brand text-white"
      >
        <Undo2 className="w-4 h-4 -scale-y-100" />
      </span>
      UniMarket
    </span>
  );
}
