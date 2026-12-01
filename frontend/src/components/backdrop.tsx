/**
 * Decorative background: soft cyan waves in the bottom corner and two dotted
 * patches, echoing the hero artwork. Fixed behind the content, never clickable,
 * hidden from screen readers.
 */
export function Backdrop() {
  return (
    <div aria-hidden="true" className="pointer-events-none fixed inset-0 -z-10 overflow-hidden">
      <svg
        className="absolute -right-24 -bottom-10 h-[28rem] w-[60rem] max-w-none opacity-80 sm:-right-10"
        viewBox="0 0 960 448"
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="wave-a" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#a5f3fc" stopOpacity="0" />
            <stop offset="1" stopColor="#22d3ee" stopOpacity="0.35" />
          </linearGradient>
          <linearGradient id="wave-b" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#bfdbfe" stopOpacity="0" />
            <stop offset="1" stopColor="#60a5fa" stopOpacity="0.25" />
          </linearGradient>
        </defs>
        <path d="M0 330C220 300 380 400 600 300S860 120 960 140V448H0Z" fill="url(#wave-b)" />
        <path d="M120 448C320 360 520 420 700 330S900 220 960 230V448Z" fill="url(#wave-a)" />
        <path
          d="M80 400C300 330 520 380 720 290S920 170 960 180"
          fill="none"
          stroke="white"
          strokeOpacity="0.7"
          strokeWidth="2"
        />
      </svg>
      <div className="dots absolute top-24 right-8 h-28 w-56 opacity-60 [mask-image:linear-gradient(to_left,black,transparent)]" />
      <div className="dots absolute bottom-24 left-6 h-24 w-48 opacity-50 [mask-image:linear-gradient(to_right,black,transparent)]" />
    </div>
  );
}
