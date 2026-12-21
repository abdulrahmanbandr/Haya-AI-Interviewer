import Link from "next/link";

/** Haya wordmark with a small voice-wave glyph. */
export default function Brand() {
  return (
    <Link href="/" className="brand" aria-label="Haya home">
      <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      Haya
      <style>{`
        .brand { display: flex; align-items: center; gap: 0.6rem; font-weight: 500; font-size: 1.15rem;
                 color: var(--on-media); letter-spacing: -0.01em; }
        .brand svg { width: 1.35rem; height: 1.35rem; }
        @media (min-width: 640px) { .brand { font-size: 1.375rem; } .brand svg { width: 1.5rem; height: 1.5rem; } }
      `}</style>
    </Link>
  );
}
