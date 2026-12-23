"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { DownloadIcon, ReportBody, ReportFrame } from "@/components/ReportView";
import { reportPdf, transcriptOf, type Language, type Report } from "@/lib/api";
import { setFluidMode } from "@/lib/fluidStore";
import { REPORT_TEXT } from "@/lib/reportText";
import { gradeOnce, session } from "@/lib/session";

type View = { kind: "grading"; language: Language } | { kind: "error"; message: string } | { kind: "ready"; report: Report };

/** The report for the interview just finished. It exists only in this tab's memory. */
export default function ReportPage() {
  const [view, setView] = useState<View>({ kind: "grading", language: "en" });
  const [downloading, setDownloading] = useState(false);
  const [downloaded, setDownloaded] = useState(false);

  useEffect(() => {
    setFluidMode("calm");
    let stop = false;
    // What to show: a report graded earlier in this tab, a new grading, or why there's none.
    const load = async (): Promise<View> => {
      const t = session.transcript && transcriptOf(session.transcript);
      if (!t) return { kind: "error", message: "There is no report here. Haya keeps nothing, so a refresh clears it — start a new interview." };
      if (!t.turns.some((x) => x.speaker === "candidate"))
        return { kind: "error", message: "No answers were recorded in this interview, so there is nothing to grade." };
      if (!stop && t.language === "ar") setView({ kind: "grading", language: "ar" });
      try {
        return { kind: "ready", report: await gradeOnce() };
      } catch (e) {
        return { kind: "error", message: e instanceof Error ? e.message : "Grading failed." };
      }
    };
    load().then((v) => { if (!stop) setView(v); });
    return () => { stop = true; };
  }, []);

  // Warn before leaving: nothing is kept, so closing or refreshing loses the report.
  useEffect(() => {
    if (view.kind !== "ready" || downloaded) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [view.kind, downloaded]);

  async function download() {
    if (view.kind !== "ready") return;
    setDownloading(true);
    try {
      const blob = await reportPdf(view.report);
      const url = URL.createObjectURL(blob);
      const a = Object.assign(document.createElement("a"), { href: url, download: "haya-interview-report.pdf" });
      a.click();
      URL.revokeObjectURL(url);
      setDownloaded(true);
    } finally {
      setDownloading(false);
    }
  }

  const language = view.kind === "ready" ? view.report.interview.language ?? "en" : view.kind === "grading" ? view.language : "en";
  const text = REPORT_TEXT[language];
  const button = view.kind === "ready" && (
    <button className="pill" lang={language} onClick={download} disabled={downloading}>
      <DownloadIcon />{downloading ? text.preparing : text.download}
    </button>
  );

  return (
    <ReportFrame download={button} smooth={view.kind === "ready"}>
      {view.kind === "grading" && (
        <div className="state" lang={language} dir={language === "ar" ? "rtl" : "ltr"}>
          <div className="pulse" aria-hidden="true" />
          <p className="state-title" aria-live="polite">{text.grading}</p>
          <p className="state-sub">{text.gradingTime}</p>
        </div>
      )}
      {view.kind === "error" && (
        <div className="state">
          <p className="state-title">{view.message}</p>
          <Link className="pill" href="/#start">Start a new interview</Link>
        </div>
      )}
      {view.kind === "ready" && <ReportBody report={view.report} sample={false} download={button} />}
    </ReportFrame>
  );
}
