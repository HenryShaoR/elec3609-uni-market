export function Modal({
  title,
  content,
  footer,
}: {
  title: string;
  content: string;
  footer?: React.ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-ink/5 p-4 backdrop-blur-sm">
      <div className="w-full max-w-sm rounded-2xl bg-paper p-6 shadow-[0_18px_44px_-24px_rgb(0_0_0/0.45)]">
        <h3 className="text-lg font-semibold text-ink">{title}</h3>
        <p className="mt-2 text-sm text-ink-soft">{content}</p>
        {footer && <div className="mt-6 flex justify-end gap-3">{footer}</div>}
      </div>
    </div>
  );
}
