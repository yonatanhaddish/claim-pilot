/**
 * Landing-page illustration: a claims call on a phone turning into an AI draft
 * that a person approves. Pure SVG (crisp at any size, no image file to load).
 * Decorative: the page text says the same thing.
 */

const font = { fontFamily: "var(--font-geist-sans), system-ui, sans-serif" };

function Row({
  y,
  label,
  value,
  chip,
  chipTone = "slate",
}: {
  y: number;
  label: string;
  value: string;
  chip: string;
  chipTone?: "slate" | "green";
}) {
  const tone =
    chipTone === "green" ? { bg: "#ecfdf5", fg: "#047857" } : { bg: "#f1f5f9", fg: "#475569" };
  return (
    <g>
      <text x="282" y={y} fontSize="11" fill="#64748b" style={font}>
        {label}
      </text>
      <text x="282" y={y + 17} fontSize="14" fontWeight="600" fill="#0f172a" style={font}>
        {value}
      </text>
      <rect x="452" y={y + 2} width="74" height="20" rx="10" fill={tone.bg} />
      <text
        x="489"
        y={y + 16}
        fontSize="11"
        fontWeight="600"
        fill={tone.fg}
        textAnchor="middle"
        style={font}
      >
        {chip}
      </text>
    </g>
  );
}

export function HeroIllustration({ className = "" }: { className?: string }) {
  const bars = [10, 22, 34, 18, 42, 28, 50, 30, 20, 38, 26, 14, 30, 18, 8];
  return (
    <svg
      viewBox="0 0 600 480"
      className={className}
      role="img"
      aria-label="A phone call to the claims line becomes an AI-drafted claim that an adjuster approves"
    >
      <defs>
        <radialGradient id="hero-glow" cx="0.55" cy="0.45" r="0.6">
          <stop offset="0" stopColor="#cffafe" />
          <stop offset="0.55" stopColor="#e0e7ff" stopOpacity="0.7" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="hero-screen" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#083344" />
          <stop offset="1" stopColor="#155e75" />
        </linearGradient>
        <linearGradient id="hero-avatar" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" />
          <stop offset="1" stopColor="#0891b2" />
        </linearGradient>
        <filter id="hero-shadow" x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="12" stdDeviation="14" floodColor="#0f172a" floodOpacity="0.12" />
        </filter>
        <pattern id="hero-dots" width="22" height="22" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.4" fill="#94a3b8" fillOpacity="0.35" />
        </pattern>
      </defs>

      {/* backdrop */}
      <circle cx="330" cy="240" r="230" fill="url(#hero-glow)" />
      <rect x="380" y="20" width="200" height="140" fill="url(#hero-dots)" />
      <rect x="20" y="360" width="180" height="100" fill="url(#hero-dots)" />

      {/* connector from the call to the draft */}
      <path
        d="M228 230 C 250 230, 250 200, 268 196"
        fill="none"
        stroke="#0891b2"
        strokeWidth="2.5"
        strokeDasharray="5 6"
        strokeLinecap="round"
      />

      {/* phone */}
      <g filter="url(#hero-shadow)">
        <rect x="58" y="62" width="176" height="340" rx="32" fill="#0f172a" />
        <rect x="68" y="74" width="156" height="316" rx="24" fill="url(#hero-screen)" />
        <rect x="124" y="82" width="44" height="8" rx="4" fill="#0f172a" />
        <text
          x="146"
          y="124"
          fontSize="12"
          fill="#a5f3fc"
          textAnchor="middle"
          fontWeight="600"
          style={font}
        >
          ClaimPilot claims line
        </text>
        <circle cx="146" cy="176" r="30" fill="url(#hero-avatar)" />
        <path
          d="M136 166h5l3 7-3.5 2a14 14 0 0 0 7.5 7.5l2-3.5 7 3v5a2.5 2.5 0 0 1-2.5 2.5A20 20 0 0 1 133.5 168.5 2.5 2.5 0 0 1 136 166Z"
          fill="white"
        />
        <text
          x="146"
          y="228"
          fontSize="14"
          fill="white"
          textAnchor="middle"
          fontWeight="600"
          style={font}
        >
          AI assistant
        </text>
        <text x="146" y="246" fontSize="11" fill="#67e8f9" textAnchor="middle" style={font}>
          02:14 · recorded
        </text>
        {bars.map((h, i) => (
          <rect
            key={i}
            x={90 + i * 7.6}
            y={290 - h / 2}
            width="4"
            height={h}
            rx="2"
            fill="#67e8f9"
            fillOpacity={0.55 + (i % 3) * 0.15}
          />
        ))}
        <rect x="96" y="326" width="100" height="22" rx="11" fill="#ffffff" fillOpacity="0.12" />
        <text x="146" y="341" fontSize="11" fill="#ecfeff" textAnchor="middle" style={font}>
          English · Français
        </text>
      </g>

      {/* claim draft card */}
      <g filter="url(#hero-shadow)">
        <rect x="262" y="132" width="282" height="262" rx="20" fill="white" />
        <text x="282" y="166" fontSize="16" fontWeight="700" fill="#0f172a" style={font}>
          CP-10012
        </text>
        <rect x="360" y="152" width="48" height="20" rx="10" fill="#ecfeff" />
        <text
          x="384"
          y="166"
          fontSize="11"
          fontWeight="600"
          fill="#0e7490"
          textAnchor="middle"
          style={font}
        >
          Voice
        </text>
        <rect x="428" y="152" width="98" height="20" rx="10" fill="#eff6ff" />
        <text
          x="477"
          y="166"
          fontSize="11"
          fontWeight="600"
          fill="#1e40af"
          textAnchor="middle"
          style={font}
        >
          AI draft ready
        </text>
        <line x1="282" y1="184" x2="526" y2="184" stroke="#e2e8f0" />
        <Row y={206} label="Incident" value="Side impact" chip="98%" />
        <Row y={252} label="Date of loss" value="Nov 30 · 6:15 p.m." chip="98%" />
        <Row y={298} label="Vehicle" value="2019 Honda Civic" chip="On policy" chipTone="green" />
        <rect x="282" y="346" width="244" height="30" rx="8" fill="#fef9c3" />
        <text x="294" y="365" fontSize="11.5" fill="#713f12" style={font}>
          “a big truck … hit my car on the right side”
        </text>
      </g>

      {/* floating: verified */}
      <g filter="url(#hero-shadow)">
        <rect x="392" y="70" width="180" height="44" rx="14" fill="white" />
        <circle cx="416" cy="92" r="11" fill="#10b981" />
        <path
          d="m411 92 3.5 3.5 6.5-6.5"
          fill="none"
          stroke="white"
          strokeWidth="2.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <text x="436" y="89" fontSize="12" fontWeight="600" fill="#0f172a" style={font}>
          Caller verified
        </text>
        <text x="436" y="104" fontSize="10.5" fill="#64748b" style={font}>
          one-time code by text
        </text>
      </g>

      {/* floating: policy cited */}
      <g filter="url(#hero-shadow)">
        <rect x="196" y="410" width="176" height="44" rx="14" fill="white" />
        <rect x="210" y="421" width="22" height="22" rx="6" fill="#ecfeff" />
        <path
          d="M216 426h7l3 3v9h-10Z"
          fill="none"
          stroke="#0e7490"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <text x="242" y="429" fontSize="12" fontWeight="600" fill="#0f172a" style={font}>
          CP-AUTO 7.2 cited
        </text>
        <text x="242" y="444" fontSize="10.5" fill="#64748b" style={font}>
          quote checked word for word
        </text>
      </g>

      {/* floating: human decides */}
      <g filter="url(#hero-shadow)">
        <rect x="392" y="410" width="168" height="44" rx="14" fill="#0e7490" />
        <circle cx="414" cy="432" r="10" fill="white" fillOpacity="0.18" />
        <circle cx="414" cy="429" r="3.5" fill="white" />
        <path d="M407 438a7 7 0 0 1 14 0" fill="white" />
        <text x="432" y="429" fontSize="12" fontWeight="600" fill="white" style={font}>
          Adjuster decides
        </text>
        <text x="432" y="444" fontSize="10.5" fill="#cffafe" style={font}>
          the AI only drafts
        </text>
      </g>
    </svg>
  );
}
