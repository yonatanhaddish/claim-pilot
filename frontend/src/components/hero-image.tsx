/**
 * The hero artwork (public/hero.jpg): a car under an insurance shield next to a
 * claim file moving through review. next/image serves it resized and lazy where
 * possible; `priority` on the landing page because it's the first thing seen.
 */
import Image from "next/image";

export function HeroImage({
  className = "",
  priority = false,
}: {
  className?: string;
  priority?: boolean;
}) {
  return (
    <Image
      src="/hero.jpg"
      alt="A car protected by an insurance shield, next to a claim file moving through review"
      width={877}
      height={877}
      priority={priority}
      sizes="(min-width: 1024px) 36rem, 90vw"
      className={`rounded-3xl shadow-xl shadow-brand-900/10 ${className}`}
    />
  );
}
