import {
  Box,
  Blender,
  Dumbbell,
  Shirt,
  ShelvingUnit,
  Cpu,
  BookText,
} from "lucide-react";

export function CategoryIcon({
  slug,
  className = "size-3.5",
}: {
  slug: string;
  className?: string;
}) {
  switch (slug) {
    case "textbooks":
      return <BookText className={className} />;
    case "electronics":
      return <Cpu className={className} />;
    case "furniture":
      return <ShelvingUnit className={className} />;
    case "clothing":
      return <Shirt className={className} />;
    case "appliances":
      return <Blender className={className} />;
    case "sports":
      return <Dumbbell className={className} />;
    case "other":
    default:
      return <Box className={className} />;
  }
}
