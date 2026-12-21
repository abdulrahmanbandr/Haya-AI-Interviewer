"use client";

import { useEffect, useState } from "react";
import { DownloadIcon, ReportBody, ReportFrame } from "@/components/ReportView";
import type { Report } from "@/lib/api";
import { setFluidMode } from "@/lib/fluidStore";

/** A real graded report of a fictional candidate, so visitors can see what they get. */
export default function SampleReportPage() {
  const [report, setReport] = useState<Report | null>(null);
  useEffect(() => {
    setFluidMode("calm");
    fetch("/sample-report.json").then((r) => r.json()).then(setReport);
  }, []);
  const button = (
    <a className="pill" href="/sample-report.pdf" download="haya-sample-report.pdf"><DownloadIcon />Download PDF</a>
  );
  return (
    <ReportFrame download={report ? button : null} smooth={!!report}>
      {report && <ReportBody report={report} sample download={button} />}
    </ReportFrame>
  );
}
