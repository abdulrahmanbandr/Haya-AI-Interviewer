"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { createPlan, getStatus, type Language, type Level } from "@/lib/api";
import { startNew } from "@/lib/session";

const LEVELS: { value: Level; label: string }[] = [
  { value: "0-1", label: "0–1" },
  { value: "1-3", label: "1–3" },
  { value: "3-5", label: "3–5" },
  { value: "5+", label: "5+" },
];

const LANGUAGES: { value: Language; label: string }[] = [
  { value: "en", label: "English" },
  { value: "ar", label: "العربية" },
];

const STEPS = ["Reading your CV…", "Picking out your projects and skills…", "Writing your interview questions…", "Almost ready…"];
const ACCEPT = [".pdf", ".docx"];

/** The start panel: CV + years of experience (+ optional job description) → plan → interview. */
export default function UploadBar() {
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [level, setLevel] = useState<Level>("0-1");
  const [language, setLanguage] = useState<Language>("en");
  const [jd, setJd] = useState("");
  const [showJd, setShowJd] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState(0);
  const [error, setError] = useState("");
  // Free interviews left. Asking also wakes the API, which sleeps when nobody uses it.
  const [free, setFree] = useState<{ left: number; total: number } | null>(null);
  const [waking, setWaking] = useState(false);

  useEffect(() => {
    let stop = false;
    const slow = setTimeout(() => !stop && setWaking(true), 2500);
    const ask = (tries: number): Promise<void> => getStatus()
      .then((s) => { if (!stop) setFree({ left: s.free_left, total: s.free_total }); })
      .catch(() => { if (tries > 0 && !stop) return new Promise((r) => setTimeout(r, 5000)).then(() => ask(tries - 1)); })
      .finally(() => { clearTimeout(slow); if (!stop) setWaking(false); });
    ask(12);
    return () => { stop = true; clearTimeout(slow); };
  }, []);

  useEffect(() => {
    if (!busy) return;
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 5000);
    return () => clearInterval(t);
  }, [busy]);

  function pick(f: File | undefined | null) {
    if (!f) return;
    if (!ACCEPT.some((ext) => f.name.toLowerCase().endsWith(ext))) {
      setError("Please choose a PDF or Word (.docx) file.");
      return;
    }
    setFile(f);
    setError("");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) { setError("Choose your CV first."); return; }
    setError(""); setBusy(true); setStep(0);
    try {
      const { plan, pass } = await createPlan(file, level, jd, language);
      startNew(plan, pass);
      router.push("/interview");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
      setBusy(false);
    }
  }

  if (busy) {
    return (
      <div className="panel glass busy" role="status" aria-live="polite" id="start">
        <span className="spinner" aria-hidden="true" />
        <span key={step} className="step">{STEPS[step]}</span>
        <span className="hint">This takes about 10 seconds.</span>
        <style>{styles}</style>
      </div>
    );
  }

  if (free && free.left <= 0) {
    return (
      <div className="panel glass busy" id="start">
        <span className="step">All free interviews have been used.</span>
        <span className="hint">Thank you for your interest in Haya. More may open soon.</span>
        <style>{styles}</style>
      </div>
    );
  }

  return (
    <form className="panel glass" onSubmit={submit} id="start" noValidate>
      <p className="free" aria-live="polite">
        {free ? <><span className="free-dot" />{free.left} of {free.total} free interviews left</>
          : waking ? "Waking Haya up… this can take a minute" : "\u00a0"}
      </p>
      {/* 1. CV */}
      <div className="field">
        <span className="label" id="cv-label">Your CV</span>
        <button
          type="button"
          aria-labelledby="cv-label"
          className={`drop ${dragging ? "over" : ""} ${file ? "has" : ""}`}
          onClick={() => fileRef.current?.click()}
          onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => { e.preventDefault(); setDragging(false); pick(e.dataTransfer.files?.[0]); }}
        >
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            {file ? (
              <path d="M5 12.5l4.5 4.5L19 7.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
            ) : (
              <path d="M12 16V5m0 0-4 4m4-4 4 4M5 19h14" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
            )}
          </svg>
          <span className="drop-text">
            {file ? <span className="name">{file.name}</span> : <>Choose a file <span className="muted drop-hint">or drop it here</span></>}
          </span>
          <span className="muted small">{file ? "Change" : "PDF or Word"}</span>
        </button>
        <input
          ref={fileRef} type="file" accept=".pdf,.docx" className="visually-hidden" tabIndex={-1}
          aria-label="Your CV, PDF or Word"
          onChange={(e) => pick(e.target.files?.[0])}
        />
      </div>

      {/* 2. Experience */}
      <fieldset className="field">
        <legend className="label">Years of experience</legend>
        <div className="seg" role="radiogroup">
          {LEVELS.map((l) => (
            <button
              key={l.value} type="button" role="radio" aria-checked={level === l.value}
              className={`seg-btn ${level === l.value ? "on" : ""}`}
              onClick={() => setLevel(l.value)}
            >
              {l.label}
            </button>
          ))}
        </div>
      </fieldset>

      {/* 3. Interview language */}
      <fieldset className="field">
        <legend className="label">Interview language</legend>
        <div className="seg two" role="radiogroup" aria-label="Interview language">
          {LANGUAGES.map((l) => (
            <button
              key={l.value} type="button" role="radio" aria-checked={language === l.value} lang={l.value}
              className={`seg-btn ${language === l.value ? "on" : ""}`}
              onClick={() => setLanguage(l.value)}
            >
              {l.label}
            </button>
          ))}
        </div>
        {language === "ar" && <p className="hint">Haya speaks Saudi dialect. Your CV can be in Arabic or English.</p>}
      </fieldset>

      {/* 4. Optional job description */}
      <div className="field">
        {showJd ? (
          <>
            <label className="label" htmlFor="jd">Job description <span className="muted">(optional)</span></label>
            <textarea
              id="jd" className="jd" rows={3} value={jd} onChange={(e) => setJd(e.target.value)}
              placeholder="Paste it here and the questions will match the role"
            />
          </>
        ) : (
          <button type="button" className="link" onClick={() => setShowJd(true)}>+ Add a job description (optional)</button>
        )}
      </div>

      {error && <p className="error" role="alert">{error}</p>}

      <button type="submit" className="pill go">Start interview</button>
      <style>{styles}</style>
    </form>
  );
}

const styles = `
  .panel { width: 34rem; max-width: 100%; border-radius: 1.75rem; padding: 1.5rem;
           display: flex; flex-direction: column; gap: 1.15rem; text-align: left;
           background: rgba(10, 12, 26, 0.55); box-shadow: 0 10px 40px rgba(0,0,0,.25); }
  .field { display: flex; flex-direction: column; gap: 0.5rem; border: 0; padding: 0; min-width: 0; }
  .label { font-size: 0.8rem; font-weight: 500; color: var(--heading); letter-spacing: 0.01em; padding: 0; }
  .muted { color: var(--body-muted); font-weight: 400; }
  .small { font-size: 0.8rem; }

  .drop { display: flex; align-items: center; gap: 0.75rem; width: 100%; height: 3.5rem; padding: 0 1rem;
          border-radius: 1rem; border: 1px dashed rgba(255,255,255,0.28); background: rgba(255,255,255,0.04);
          text-align: left; transition: border-color var(--duration-fast), background var(--duration-fast); }
  .drop:hover, .drop.over { border-color: var(--cyan); background: rgba(62,230,255,0.06); }
  .drop.has { border-style: solid; border-color: rgba(62,230,255,0.5); }
  .drop:focus-visible { outline: none; box-shadow: 0 0 0 2px rgba(255,255,255,.6); }
  .drop svg { width: 1.25rem; height: 1.25rem; flex: none; color: var(--body-muted); }
  .drop.has svg { color: var(--cyan); }
  .drop-text { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 0.95rem; }
  .name { color: var(--heading); }

  .seg { display: grid; grid-template-columns: repeat(4, 1fr); gap: 0.35rem; padding: 0.3rem; border-radius: 9999px;
         background: rgba(255,255,255,0.05); border: 1px solid var(--glass-border); }
  .seg.two { grid-template-columns: repeat(2, 1fr); }
  .seg-btn { height: 2.5rem; border-radius: 9999px; font-size: 0.9rem; color: var(--body-muted);
             transition: background var(--duration-fast) var(--ease-entrance), color var(--duration-fast); }
  .seg-btn:hover { color: var(--heading); }
  .seg-btn.on { background: var(--action-inverse); color: var(--action-inverse-fg); font-weight: 500; }
  .seg-btn:focus-visible { outline: none; box-shadow: 0 0 0 2px rgba(255,255,255,.6); }

  .link { align-self: flex-start; padding: 0; font-size: 0.85rem; color: var(--body-muted); transition: color var(--duration-fast); }
  .link:hover { color: var(--heading); }
  .jd { width: 100%; border-radius: 1rem; padding: 0.75rem 1rem; font-size: 0.9rem; resize: vertical; outline: none;
        color: var(--heading); background: rgba(255,255,255,0.04); border: 1px solid var(--glass-border); }
  .jd:focus { border-color: rgba(255,255,255,0.4); }
  .jd::placeholder { color: var(--body-muted); }

  .free { display: flex; align-items: center; gap: 0.5rem; margin: -0.25rem 0 -0.35rem; min-height: 1.2em;
          font-size: 0.8rem; color: var(--body-muted); }
  .free-dot { width: 0.5rem; height: 0.5rem; border-radius: 50%; background: var(--cyan); box-shadow: 0 0 8px var(--cyan); }
  .go { width: 100%; height: 3rem; margin-top: 0.25rem; }
  .error { font-size: 0.85rem; color: #ff9fe5; margin-top: -0.25rem; }

  .busy { align-items: center; justify-content: center; gap: 0.75rem; min-height: 14rem; text-align: center; }
  .step { font-size: 1.05rem; color: var(--heading); animation: stepIn 500ms var(--ease-entrance); }
  .hint { font-size: 0.8rem; color: var(--body-muted); }
  @keyframes stepIn { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
  .spinner { width: 1.4rem; height: 1.4rem; border-radius: 50%; border: 2px solid rgba(255,255,255,.25);
             border-top-color: var(--cyan); animation: spin 900ms linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }

  @media (max-width: 639px) { .drop-hint { display: none; } }
  @media (min-width: 640px) {
    .panel { padding: 1.75rem; }
    .drop { height: 3.75rem; }
  }
`;
