import Link from "next/link";
import Brand from "@/components/Brand";
import { Reveal, Words } from "@/components/Reveal";
import UploadBar from "@/components/UploadBar";
import LandingMode from "./LandingMode";

const STEPS = [
  { n: "1", title: "Upload your CV", body: "Haya reads your projects and skills and writes questions for you, at your level. Add a job description to match a role." },
  { n: "2", title: "Talk it through", body: "A natural voice interview: one question at a time, follow-ups when an answer is vague, and time to think." },
  { n: "3", title: "Get your report", body: "Every answer graded, with quotes from what you said, why, and what a strong answer covers. Download it as a PDF — Haya keeps no copy." },
];

export default function Home() {
  return (
    <main className="home">
      <LandingMode />
      <section className="hero">
        <Reveal as="header" delay={150} fromTop className="nav">
          <Brand />
          <nav className="links glass" aria-label="Main">
            <a href="#how">How it works</a>
            <Link href="/report/sample">Sample report</Link>
            <a href="#privacy">Privacy</a>
          </nav>
          <a href="#start" className="pill">Start practicing</a>
        </Reveal>

        <div className="center">
          <Words as="h1" className="title" text="HAYA" delay={320} stagger={85} duration={720} rise={26} />
          <Words as="p" className="tagline" text="Your agent interviewer" delay={560} stagger={85} duration={720} rise={18} />
          <Words as="p" className="sub" text="Upload your CV, talk to an AI interviewer, and get a graded report on every answer." delay={1150} stagger={22} duration={600} rise={14} />
          <Reveal delay={1450} className="form-wrap"><UploadBar /></Reveal>
        </div>

        <Reveal as="footer" delay={1650} className="foot">Nothing is saved · your interview stays in this tab</Reveal>
      </section>

      <section id="how" className="how">
        <h2>How it works</h2>
        <ol className="steps">
          {STEPS.map((s) => (
            <li key={s.n} className="step glass">
              <span className="num">{s.n}</span>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
      </section>

      <section id="privacy" className="privacy glass">
        <h2>Your data</h2>
        <p>
          Haya saves nothing. Your CV is read once to write your questions, then discarded. Your interview and
          report live only in this browser tab: refresh or close it and they are gone, so download the PDF to keep
          your report. While the interview runs, speech and AI services process your words to transcribe, reply and
          grade; Haya itself stores none of it.
        </p>
      </section>

      <footer className="end">© 2026 Haya · Practice out loud.</footer>

      <style>{`
        .home { position: relative; z-index: 10; }
        .hero { position: relative; display: flex; flex-direction: column; align-items: center; justify-content: center;
                min-height: 100lvh; width: 100%; text-align: center; padding: 6rem 1.25rem 4.5rem; }
        .nav { position: absolute; inset-inline: 0; top: 0; display: flex; align-items: center; justify-content: space-between;
               padding: 1.25rem; z-index: 20; }
        .links { display: none; position: absolute; left: 50%; transform: translateX(-50%); height: 3rem; align-items: center;
                 gap: 2.25rem; border-radius: 9999px; padding: 0 1.75rem; }
        .links a { font-size: 0.95rem; color: var(--body-muted); white-space: nowrap;
                   transition: color var(--duration-fast) var(--ease-entrance); }
        .links a:hover { color: var(--heading); }
        .center { position: relative; display: flex; flex-direction: column; align-items: center; width: 100%; max-width: 22rem; }
        .title { font-size: 4.5rem; font-weight: 500; line-height: 1; letter-spacing: 0.04em; margin-right: -0.04em;
                 color: var(--heading); }
        .tagline { margin-top: 0.6rem; font-size: 1.5rem; font-weight: 500; line-height: 1.2; letter-spacing: -0.01em;
                   color: var(--heading); }
        .sub { margin-top: 1rem; max-width: 20rem; font-size: 1rem; line-height: 1.5; color: var(--body-muted); }
        .form-wrap { margin-top: 1.75rem; display: flex; justify-content: center; width: 100%; }
        .foot { position: absolute; inset-inline: 0; bottom: 0; display: flex; justify-content: center; padding: 1.25rem;
                font-size: 0.72rem; color: var(--body-muted); }
        .how { padding: 6rem 1.25rem 3rem; max-width: 72rem; margin: 0 auto; text-align: center; }
        .how h2, .privacy h2 { font-size: 1.75rem; font-weight: 500; letter-spacing: -0.02em; }
        .steps { list-style: none; padding: 0; margin-top: 2rem; display: grid; gap: 1rem; text-align: left; }
        .step { border-radius: 1.5rem; padding: 1.5rem; }
        .num { display: inline-flex; width: 2rem; height: 2rem; align-items: center; justify-content: center; border-radius: 50%;
               background: var(--action-inverse); color: var(--action-inverse-fg); font-weight: 500; font-size: 0.9rem; }
        .step h3 { margin-top: 1rem; font-size: 1.15rem; font-weight: 500; }
        .step p { margin-top: 0.5rem; color: var(--body-muted); line-height: 1.55; font-size: 0.95rem; }
        .privacy { max-width: 46rem; margin: 2rem 1.25rem 0; padding: 2rem; border-radius: 1.5rem; text-align: center; }
        .privacy p { margin-top: 0.75rem; color: var(--body-muted); line-height: 1.6; }
        .end { padding: 3rem 1.25rem 2rem; text-align: center; font-size: 0.8rem; color: var(--body-muted); }
        @media (min-width: 640px) {
          .hero { padding: 7rem 2.5rem 5rem; }
          .nav { padding: 1.75rem 2.5rem; }
          .links { display: flex; }
          .center { max-width: 40rem; }
          .title { font-size: 6rem; }
          .tagline { font-size: 2rem; }
          .sub { margin-top: 1.25rem; max-width: 34rem; font-size: 1.1rem; }
          .form-wrap { margin-top: 2.25rem; }
          .foot { padding: 1.5rem 2.5rem; font-size: 0.8rem; }
          .steps { grid-template-columns: repeat(3, 1fr); }
          .privacy { margin: 2rem auto 0; }
        }
        @media (min-width: 1024px) {
          .center { max-width: 52rem; }
          .title { font-size: 7.5rem; }
          .tagline { font-size: 2.25rem; }
          .sub { max-width: none; font-size: 1.2rem; }
        }
      `}</style>
    </main>
  );
}
