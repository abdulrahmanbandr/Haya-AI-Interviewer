"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { DownloadIcon, ReportBody, ReportFrame } from "@/components/ReportView";
import { createReport, reportPdf, type Report } from "@/lib/api";
import { setFluidMode } from "@/lib/fluidStore";
import { session } from "@/lib/session";

type View = { kind: "grading" } | { kind: "error"; message: string } | { kind: "ready"; report: Report };

/** The report for the interview just finished. It exists only in this tab's memory. */
export default function ReportPage() {
  const [view, setView] = useState<View>({ kind: "grading" });
  const [downloading, setDownloading] = useState(false);
  const [downloaded, setDownloaded] = useState(false);

  useEffect(() => {
    setFluidMode("calm");
    let stop = false;
    // What to show: a report graded earlier in this tab, a new grading, or why there's none.
    const load = async (): Promise<View> => {
      if (session.report) return { kind: "ready", report: session.report };
      const t = session.transcript;
      if (!t) return { kind: "error", message: "There is no report here. Haya keeps nothing, so a refresh clears it — start a new interview." };
      if (!t.turns.some((x) => x.speaker === "candidate"))
        return { kind: "error", message: "No answers were recorded in this interview, so there is nothing to grade." };
      try {
        session.report = await createReport(t);
        return { kind: "ready", report: session.report };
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

  const button = view.kind === "ready" && (
    <button className="pill" onClick={download} disabled={downloading}>
      <DownloadIcon />{downloading ? "Preparing PDF…" : "Download PDF"}
    </button>
  );

  return (
    <ReportFrame download={button} smooth={view.kind === "ready"}>
      {view.kind === "grading" && (
        <div className="state">
          <div className="pulse" aria-hidden="true" />
          <p className="state-title" aria-live="polite">Grading your answers…</p>
          <p className="state-sub">This takes about 20 seconds.</p>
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
