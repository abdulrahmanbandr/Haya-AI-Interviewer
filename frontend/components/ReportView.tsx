"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import Lenis from "lenis";
import Brand from "@/components/Brand";
import { Reveal, Words } from "@/components/Reveal";
import type { Evaluation, Language, Report, Verdict } from "@/lib/api";
import { REPORT_TEXT } from "@/lib/reportText";

const COLOR: Record<Verdict, string> = {
  correct: "var(--cyan)", partially_correct: "var(--violet)", incorrect: "var(--magenta)", not_answered: "var(--grey)",
};
const ORDER: Verdict[] = ["correct", "partially_correct", "incorrect", "not_answered"];

/** Page frame for the report screens: nav with the download button, and smooth scrolling. */
export function ReportFrame({ download, children, smooth }: { download?: ReactNode; children: ReactNode; smooth: boolean }) {
  useEffect(() => {
    if (!smooth || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const lenis = new Lenis({ smoothWheel: true });
    let raf = 0;
    const loop = (t: number) => { lenis.raf(t); raf = requestAnimationFrame(loop); };
    raf = requestAnimationFrame(loop);
    return () => { cancelAnimationFrame(raf); lenis.destroy(); };
  }, [smooth]);

  return (
    <main className="rp">
      <Reveal as="header" delay={100} fromTop className="rp-nav">
        <Brand />
        {download}
      </Reveal>
      {children}
      <style>{`
        .rp { position: relative; z-index: 10; min-height: 100lvh; padding: 0 1.25rem 4rem; }
        .rp-nav { position: relative; z-index: 20; display: flex; align-items: center; justify-content: space-between; padding: 1.25rem 0; }
        .state { min-height: 80lvh; display: flex; flex-direction: column; align-items: center; justify-content: center;
                 gap: 1rem; text-align: center; }
        .state-title { font-size: 1.6rem; font-weight: 500; letter-spacing: -0.02em; max-width: 30rem; }
        .state-sub { color: var(--body-muted); max-width: 30rem; line-height: 1.5; }
        .pulse { width: 4rem; height: 4rem; border-radius: 50%;
                 background: conic-gradient(var(--cyan), var(--violet), var(--magenta), var(--cyan));
                 animation: spin 2.4s linear infinite, breathe 2.4s ease-in-out infinite; filter: blur(2px); }
        @keyframes spin { to { transform: rotate(360deg); } }
        @keyframes breathe { 50% { scale: 0.8; opacity: 0.7; } }
        @media (min-width: 640px) { .rp { padding: 0 2.5rem 5rem; } .rp-nav { padding: 1.75rem 0; } }
      `}</style>
    </main>
  );
}

export function DownloadIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" fill="none" aria-hidden="true">
      <path d="M12 4v11m0 0-4-4m4 4 4-4M5 20h14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function ReportBody({ report, sample, download }: { report: Report; sample: boolean; download: ReactNode }) {
  const { interview: iv, overall, evaluations } = report;
  const language = iv.language ?? "en";
  const text = REPORT_TEXT[language];
  const counts = ORDER.map((v) => ({ v, n: evaluations.filter((e) => e.verdict === v).length })).filter((c) => c.n);
  const date = new Date(iv.started_at);
  const when = isNaN(date.getTime()) ? "" : date.toLocaleDateString(text.locale, { day: "numeric", month: "short", year: "numeric" });

  return (
    <div className="body" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>
      <section className="top">
        <Reveal as="p" delay={150} className="badge glass">
          {sample ? text.sample : text.onlyHere}
        </Reveal>
        <Reveal as="p" delay={200} className="eyebrow">
          <bdi>{iv.role_title}</bdi>{iv.level ? ` · ${text.levels[iv.level] ?? iv.level}` : ""}{when ? ` · ${when}` : ""}
        </Reveal>
        <Words as="h1" className="headline" text={text.title} delay={300} stagger={85} duration={720} rise={26} />

        <Reveal delay={700} className="score">
          <div className="bar" role="img" aria-label={counts.map((c) => `${c.n} ${text.verdicts[c.v].toLowerCase()}`).join(", ")}>
            {counts.map((c, i) => (
              <span key={c.v} className="seg" style={{ background: COLOR[c.v], flexGrow: c.n, animationDelay: `${900 + i * 150}ms` }} />
            ))}
          </div>
          <ul className="legend">
            {counts.map((c) => (
              <li key={c.v}><span className="dot" style={{ background: COLOR[c.v] }} />{c.n} {text.verdicts[c.v].toLowerCase()}</li>
            ))}
          </ul>
          <p className="answered">{text.answered(iv.questions_answered, iv.questions_total)}</p>
        </Reveal>

        <Reveal delay={900} as="p" className="summary">{overall.summary}</Reveal>
      </section>

      <section className="two">
        <InView className="panel glass">
          <h2><span className="dot" style={{ background: "var(--cyan)" }} />{text.strengths}</h2>
          <ul>{overall.strengths.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </InView>
        <InView className="panel glass" delay={120}>
          <h2><span className="dot" style={{ background: "var(--magenta)" }} />{text.improve}</h2>
          <ul>{overall.weak_areas.map((s, i) => <li key={i}>{s}</li>)}</ul>
        </InView>
      </section>
      <InView className="panel glass wide">
        <h2><span className="dot" style={{ background: "var(--violet)" }} />{text.structure}</h2>
        <p>{overall.structure_feedback}</p>
      </InView>

      <h2 className="section-title">{text.byQuestion}</h2>
      <ol className="qs">{evaluations.map((e, i) => <QuestionCard key={i} e={e} n={i + 1} language={language} />)}</ol>

      <div className="again">
        {download}
        <Link className="pill" href="/#start">{text.again}</Link>
      </div>
      <p className="note">{text.note}</p>

      <style>{`
        .body { max-width: 52rem; margin: 0 auto; }
        .top { padding: 3rem 0 2rem; display: flex; flex-direction: column; align-items: center; text-align: center; gap: 1rem; }
        .eyebrow { color: var(--body-muted); font-size: 0.9rem; }
        .headline { font-size: 2.4rem; font-weight: 500; letter-spacing: -0.02em; line-height: 1.1; }
        .score { width: 100%; max-width: 34rem; margin-top: 0.75rem; }
        .bar { display: flex; gap: 4px; height: 0.7rem; border-radius: 9999px; overflow: hidden; }
        .seg { flex-basis: 0; border-radius: 9999px; transform-origin: left; transform: scaleX(0); animation: grow 900ms var(--ease-entrance) forwards; }
        [dir="rtl"] .seg { transform-origin: right; }
        /* Spacing between letters breaks joined Arabic writing. */
        .body:lang(ar) :is(.headline, .section-title, .label) { letter-spacing: 0; }
        .body:lang(ar) .headline { line-height: 1.35; }
        .body:lang(ar) blockquote { font-style: normal; }
        @keyframes grow { to { transform: scaleX(1); } }
        .legend { list-style: none; padding: 0; margin-top: 0.9rem; display: flex; flex-wrap: wrap; justify-content: center;
                  gap: 0.5rem 1.25rem; font-size: 0.88rem; color: var(--body-muted); }
        .legend li { display: inline-flex; align-items: center; gap: 0.4rem; }
        .answered { margin-top: 0.6rem; font-size: 0.82rem; color: var(--body-muted); }
        .summary { margin-top: 0.75rem; font-size: 1.1rem; line-height: 1.6; color: var(--heading); max-width: 44rem; }
        .dot { display: inline-block; width: 0.55rem; height: 0.55rem; border-radius: 50%; flex: none; }
        .two { display: grid; gap: 1rem; align-items: start; }
        .panel { border-radius: 1.5rem; padding: 1.5rem; background: rgba(8, 10, 22, 0.62); }
        .panel.wide { margin-top: 1rem; }
        .panel h2 { display: flex; align-items: center; gap: 0.55rem; font-size: 1.05rem; font-weight: 500; }
        .panel ul { margin-top: 0.85rem; padding-inline-start: 1.1rem; display: grid; gap: 0.6rem; color: var(--body-muted); line-height: 1.55; }
        .panel p { margin-top: 0.85rem; color: var(--body-muted); line-height: 1.6; }
        .section-title { margin: 3.5rem 0 1.25rem; font-size: 1.6rem; font-weight: 500; letter-spacing: -0.02em; text-align: center; }
        .qs { list-style: none; padding: 0; display: grid; gap: 1rem; }
        .again { display: flex; justify-content: center; gap: 0.75rem; margin-top: 3rem; flex-wrap: wrap; }
        .note { margin-top: 1.5rem; text-align: center; font-size: 0.78rem; color: var(--body-muted); }
        @media (min-width: 640px) { .headline { font-size: 3.5rem; } .two { grid-template-columns: 1fr 1fr; } }
      `}</style>
    </div>
  );
}

function QuestionCard({ e, n, language }: { e: Evaluation; n: number; language: Language }) {
  const text = REPORT_TEXT[language];
  const color = COLOR[e.verdict];
  return (
    <InView as="li" className="q glass">
      <div className="q-head">
        <span className="q-n">{n}</span>
        <h3>{e.question}</h3>
      </div>
      <span className="verdict" style={{ color, borderColor: color }}>{text.verdicts[e.verdict]}</span>
      <p className="label">{text.yourAnswer}</p>
      <p className="text">{e.answer_summary}</p>
      {e.evidence.length > 0 && (
        <>
          <p className="label">{text.youSaid}</p>
          {e.evidence.map((q, i) => <blockquote key={i}>{language === "ar" ? `«${q}»` : `“${q}”`}</blockquote>)}
        </>
      )}
      <p className="label">{text.why}</p>
      <p className="text">{e.explanation}</p>
      {e.ideal_answer && (
        <details>
          <summary>{text.strong}</summary>
          <p className="text">{e.ideal_answer}</p>
        </details>
      )}
      <style>{`
        .q { border-radius: 1.5rem; padding: 1.5rem; display: flex; flex-direction: column; align-items: flex-start; background: rgba(8, 10, 22, 0.62); }
        .q-head { display: flex; gap: 0.85rem; align-items: flex-start; }
        .q-n { flex: none; width: 1.9rem; height: 1.9rem; border-radius: 50%; display: inline-flex; align-items: center;
               justify-content: center; background: var(--action-inverse); color: var(--action-inverse-fg); font-size: 0.85rem; font-weight: 500; }
        .q h3 { font-size: 1.1rem; font-weight: 500; line-height: 1.4; }
        .verdict { margin-top: 0.9rem; font-size: 0.8rem; font-weight: 500; border: 1px solid; border-radius: 9999px;
                   padding: 0.25rem 0.75rem; background: rgba(4,5,12,0.35); }
        .label { margin-top: 1.1rem; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.08em; color: var(--body-muted); }
        .text { margin-top: 0.35rem; line-height: 1.6; color: var(--heading); }
        blockquote { margin-top: 0.5rem; padding-inline-start: 0.9rem; border: 0 solid; border-inline-start-width: 2px; line-height: 1.55; font-style: italic;
                     color: #dfe3ee; border-image: linear-gradient(var(--cyan), var(--magenta)) 1; }
        details { margin-top: 1.1rem; width: 100%; }
        summary { cursor: pointer; font-size: 0.9rem; color: var(--body-muted); list-style: none; }
        summary::before { content: "+ "; color: var(--cyan); }
        details[open] summary::before { content: "− "; }
        summary:hover { color: var(--heading); }
      `}</style>
    </InView>
  );
}

/** Fades and slides in when scrolled into view. */
function InView({ as: Tag = "div", className = "", delay = 0, children }: {
  as?: "div" | "li"; className?: string; delay?: number; children: ReactNode;
}) {
  const ref = useRef<HTMLElement>(null);
  const [on, setOn] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const io = new IntersectionObserver(([en]) => {
      if (en.isIntersecting) { setOn(true); io.disconnect(); }
    }, { threshold: 0.12 });
    io.observe(el);
    return () => io.disconnect();
  }, []);
  return (
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    <Tag ref={ref as any} className={`reveal ${on ? "in" : ""} ${className}`} style={{ transitionDelay: `${delay}ms` }}>
      {children}
    </Tag>
  );
}
