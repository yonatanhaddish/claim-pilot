/**
 * Landing-page illustration: auto insurance. A protective shield around a car,
 * next to a claim file (policy, vehicle, damage) moving from "reported" through
 * "AI draft" to a person's review. Pure SVG: crisp at any size, no image file.
 * Decorative: the page text says the same thing.
 */

const font = { fontFamily: "var(--font-geist-sans), system-ui, sans-serif" };

function Row({
  y,
  label,
  value,
  chip,
  green = false,
}: {
  y: number;
  label: string;
  value: string;
  chip: string;
  green?: boolean;
}) {
  const tone = green ? { bg: "#ecfdf5", fg: "#047857" } : { bg: "#f1f5f9", fg: "#475569" };
  return (
    <g>
      <text x="314" y={y} fontSize="11" fill="#64748b" style={font}>
        {label}
      </text>
      <text x="314" y={y + 17} fontSize="14" fontWeight="600" fill="#0f172a" style={font}>
        {value}
      </text>
      <rect x="470" y={y + 2} width="66" height="20" rx="10" fill={tone.bg} />
      <text
        x="503"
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

function Step({ x, label, done }: { x: number; label: string; done: boolean }) {
  return (
    <g>
      <circle
        cx={x}
        cy="352"
        r="10"
        fill={done ? "#0e7490" : "white"}
        stroke="#0e7490"
        strokeWidth="2"
      />
      {done ? (
        <path
          d={`m${x - 4} 352 3 3 5.5-5.5`}
          fill="none"
          stroke="white"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      ) : (
        <circle cx={x} cy="352" r="3.5" fill="#0e7490" />
      )}
      <text x={x} y="377" fontSize="10.5" fill="#475569" textAnchor="middle" style={font}>
        {label}
      </text>
    </g>
  );
}

export function HeroIllustration({ className = "" }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 600 480"
      className={className}
      role="img"
      aria-label="An insured car under a protective shield next to an auto claim file that an adjuster reviews"
    >
      <defs>
        <radialGradient id="hero-glow" cx="0.5" cy="0.45" r="0.6">
          <stop offset="0" stopColor="#cffafe" />
          <stop offset="0.55" stopColor="#e0e7ff" stopOpacity="0.7" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="hero-shield" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22d3ee" />
          <stop offset="1" stopColor="#0e7490" />
        </linearGradient>
        <linearGradient id="hero-shield-inner" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" stopOpacity="0.22" />
          <stop offset="1" stopColor="#ffffff" stopOpacity="0.05" />
        </linearGradient>
        <filter id="hero-shadow" x="-20%" y="-20%" width="140%" height="150%">
          <feDropShadow dx="0" dy="12" stdDeviation="14" floodColor="#0f172a" floodOpacity="0.12" />
        </filter>
        <pattern id="hero-dots" width="22" height="22" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.4" fill="#94a3b8" fillOpacity="0.35" />
        </pattern>
      </defs>

      {/* backdrop */}
      <circle cx="310" cy="240" r="230" fill="url(#hero-glow)" />
      <rect x="400" y="14" width="190" height="120" fill="url(#hero-dots)" />
      <rect x="14" y="360" width="170" height="110" fill="url(#hero-dots)" />

      {/* road line under the shield */}
      <path d="M40 398h250" stroke="#cbd5e1" strokeWidth="3" strokeLinecap="round" />
      <path
        d="M60 398h30M120 398h30M180 398h30M240 398h30"
        stroke="white"
        strokeWidth="3"
        strokeLinecap="round"
      />

      {/* shield + car */}
      <g filter="url(#hero-shadow)">
        <path
          d="M165 72 268 110V214c0 74-44 128-103 154C106 342 62 288 62 214V110L165 72Z"
          fill="url(#hero-shield)"
        />
        <path
          d="M165 92 250 123v91c0 62-36 108-85 131-49-23-85-69-85-131v-91l85-31Z"
          fill="url(#hero-shield-inner)"
        />
        {/* car (side view) */}
        <g>
          <path
            d="M96 246c0-5 4-9 9-9h10l17-24c4-6 10-9 17-9h40c7 0 13 3 18 8l20 25h8c8 0 14 6 14 14v14c0 4-3 7-7 7H103c-4 0-7-3-7-7v-19Z"
            fill="white"
          />
          <path d="M140 216c2-3 5-5 9-5h16v26h-34l9-21Z" fill="#a5f3fc" />
          <path d="M173 211h17c4 0 7 2 9 4l17 22h-43v-26Z" fill="#a5f3fc" />
          <rect x="166" y="246" width="12" height="3" rx="1.5" fill="#94a3b8" />
          <circle cx="128" cy="274" r="15" fill="#0f172a" />
          <circle cx="128" cy="274" r="6" fill="#e2e8f0" />
          <circle cx="206" cy="274" r="15" fill="#0f172a" />
          <circle cx="206" cy="274" r="6" fill="#e2e8f0" />
          <rect x="226" y="248" width="9" height="6" rx="2" fill="#fde68a" />
        </g>
        {/* protected check */}
        <circle cx="250" cy="112" r="20" fill="#10b981" stroke="white" strokeWidth="4" />
        <path
          d="m241 112 6 6 11-11"
          fill="none"
          stroke="white"
          strokeWidth="3"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </g>

      {/* claim file */}
      <g filter="url(#hero-shadow)">
        <rect x="294" y="116" width="262" height="282" rx="20" fill="white" />
        <text x="314" y="146" fontSize="11" fill="#64748b" style={font}>
          Auto claim
        </text>
        <text x="314" y="166" fontSize="17" fontWeight="700" fill="#0f172a" style={font}>
          CP-10012
        </text>
        <rect x="438" y="151" width="98" height="20" rx="10" fill="#eff6ff" />
        <text
          x="487"
          y="165"
          fontSize="11"
          fontWeight="600"
          fill="#1e40af"
          textAnchor="middle"
          style={font}
        >
          AI draft ready
        </text>
        <line x1="314" y1="184" x2="536" y2="184" stroke="#e2e8f0" />
        <Row y={204} label="Policy" value="AUT-4821-0093" chip="In force" green />
        <Row y={248} label="Insured vehicle" value="2019 Honda Civic" chip="On policy" green />
        <Row y={292} label="Damage" value="Rear bumper, trunk" chip="98%" />
        <line x1="335" y1="352" x2="515" y2="352" stroke="#cbd5e1" strokeWidth="2" />
        <line x1="335" y1="352" x2="425" y2="352" stroke="#0e7490" strokeWidth="2" />
        <Step x={335} label="Reported" done />
        <Step x={425} label="AI draft" done />
        <Step x={515} label="Review" done={false} />
      </g>

      {/* floating: policy wording */}
      <g filter="url(#hero-shadow)">
        <rect x="384" y="52" width="184" height="46" rx="14" fill="white" />
        <rect x="398" y="64" width="22" height="22" rx="6" fill="#ecfeff" />
        <path
          d="M404 69h7l3 3v10h-10Z"
          fill="none"
          stroke="#0e7490"
          strokeWidth="1.6"
          strokeLinejoin="round"
        />
        <text x="430" y="72" fontSize="12" fontWeight="600" fill="#0f172a" style={font}>
          Policy wording cited
        </text>
        <text x="430" y="88" fontSize="10.5" fill="#64748b" style={font}>
          CP-AUTO 7.2 · Collision
        </text>
      </g>

      {/* floating: human decides */}
      <g filter="url(#hero-shadow)">
        <rect x="360" y="414" width="196" height="46" rx="14" fill="#0e7490" />
        <circle cx="384" cy="437" r="11" fill="white" fillOpacity="0.18" />
        <circle cx="384" cy="433" r="4" fill="white" />
        <path d="M376 443a8 8 0 0 1 16 0" fill="white" />
        <text x="404" y="433" fontSize="12" fontWeight="600" fill="white" style={font}>
          Adjuster decides
        </text>
        <text x="404" y="449" fontSize="10.5" fill="#cffafe" style={font}>
          the AI never approves or denies
        </text>
      </g>
    </svg>
  );
}
