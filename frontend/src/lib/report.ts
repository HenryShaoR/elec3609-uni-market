export const REPORT_REASONS = [
  { value: "prohibited", label: "Prohibited item" },
  { value: "misleading", label: "Misleading description" },
  { value: "scam", label: "Suspected scam" },
  { value: "offensive", label: "Offensive content" },
  { value: "other", label: "Something else" },
];

export const REPORT_STATUS_STYLES: Record<string, string> = {
  open: "border-warn bg-warn-tint text-warn",
  reviewing: "border-warn bg-warn-tint text-warn",
  upheld: "border-brand bg-brand-tint text-brand-dark",
  dismissed: "border-ink-faint bg-ink-faint/15 text-ink-soft",
};

export const REPORT_BADGE =
  "inline-block min-w-[6rem] rounded-md border px-2 py-0.5 text-center text-xs font-semibold";
