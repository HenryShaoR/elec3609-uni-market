import { useEffect } from "react";
import { Package, X } from "lucide-react";
import { ReportedProductView } from "./ReportedProductView";
import type { ReportedProduct, AdminListing } from "../lib/api";

export interface AdminProductModalProps {
  product: ReportedProduct | AdminListing;
  onClose: () => void;
}

export function AdminProductModal({
  product,
  onClose,
}: AdminProductModalProps) {
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        onClose();
      }
    }
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/30 p-4 backdrop-blur-sm animate-rise">
      <div className="flex w-full max-w-3xl flex-col gap-4 rounded-2xl border border-line bg-surface p-6 shadow-xl max-h-[90vh]">
        <div className="flex items-center justify-between border-b border-line pb-3">
          <div className="flex items-center gap-2">
            <Package className="size-5 text-brand shrink-0" />
            <h3 className="text-base font-semibold text-ink">
              Listing Audit Details
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-ink-soft transition-colors hover:bg-paper hover:text-ink cursor-pointer"
            aria-label="Close"
          >
            <X className="size-5" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto pr-1">
          <ReportedProductView
            product={product as any}
          />
        </div>
      </div>
    </div>
  );
}
