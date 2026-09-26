interface AvatarProps {
  name?: string | null;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const SIZES = {
  sm: "size-8 text-xs",
  md: "size-10 text-sm",
  lg: "size-14 text-xl",
};

export function Avatar({ name, size = "lg", className = "" }: AvatarProps) {
  const initial = (name?.trim() || "?").charAt(0).toUpperCase();

  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full bg-brand-tint font-semibold text-brand-dark ${SIZES[size]} ${className}`}
    >
      {initial}
    </span>
  );
}
