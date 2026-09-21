import { useNavigate } from 'react-router-dom'

export function BackLink({ fallback = '/products' }: { fallback?: string }) {
  const navigate = useNavigate()

  return (
    <button
      type="button"
      onClick={() => (window.history.length > 1 ? navigate(-1) : navigate(fallback))}
      className="-ml-1 inline-flex w-fit items-center gap-1.5 rounded-lg px-1 py-0.5 text-sm
        text-ink-soft transition-colors duration-200 hover:text-ink"
    >
      <svg
        viewBox="0 0 24 24"
        aria-hidden
        className="size-4"
        fill="none"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M19 12H5M11 18l-6-6 6-6" />
      </svg>
      Back
    </button>
  )
}
