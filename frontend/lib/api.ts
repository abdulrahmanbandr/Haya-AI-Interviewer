// Client for the Haya backend (FastAPI, backend/app/api.py). The backend keeps nothing about
// the candidate: each call sends what it needs, often as a signed pass from the step before.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Level = "0-1" | "1-3" | "3-5" | "5+";
export type Language = "en" | "ar"; // ar = Saudi dialect
export type Verdict = "correct" | "partially_correct" | "incorrect" | "not_answered";

export interface Plan {
  role_title: string; level: Level; minutes: number; questions: string[]; keyterms: string[];
  language?: Language;
}
export interface Transcript {
  role_title: string; level: Level | null; language?: Language; questions: string[]; questions_asked: number;
  end_reason: string; started_at: string;
  turns: { speaker: "interviewer" | "candidate"; text: string; question_idx: number | null }[];
}
/** Proof from the API or the agent that a plan or transcript is real; passed on unchanged. */
export interface SignedPass { data: string; sig: string }

/** An error the API explained (shown to the candidate as is). */
export class ApiError extends Error {}

export function transcriptOf(p: SignedPass): Transcript | null {
  try { return JSON.parse(p.data).body.transcript as Transcript; } catch { return null; }
}

export interface Evaluation {
  question: string; answer_summary: string; verdict: Verdict;
  evidence: string[]; explanation: string; ideal_answer: string;
}
export interface Report {
  interview: { role_title: string; level: Level | null; language?: Language; started_at: string;
               questions_total: number; questions_answered: number; end_reason: string };
  overall: { summary: string; strengths: string[]; weak_areas: string[]; structure_feedback: string };
  evaluations: Evaluation[];
}

/** A random ID for this browser, so each person gets one free interview. It says nothing
 *  about who you are; the API only keeps a scrambled version of it. */
function deviceId(): string {
  try {
    let id = localStorage.getItem("haya-device");
    if (!id) { id = crypto.randomUUID(); localStorage.setItem("haya-device", id); }
    return id;
  } catch { return "unavailable"; }
}

async function send(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init, headers: { ...(init.headers ?? {}), "x-haya-device": deviceId() },
  });
  if (!res.ok) {
    let msg = `Something went wrong (${res.status}).`;
    try { const d = (await res.json()).detail; if (typeof d === "string") msg = d; } catch {}
    throw new ApiError(msg);
  }
  return res;
}
const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

export async function getStatus(): Promise<{ free_total: number; free_left: number }> {
  return (await send("/api/status")).json();
}

export async function createPlan(cv: File, level: Level, jobDescription: string, language: Language): Promise<{ plan: Plan; pass: SignedPass }> {
  const body = new FormData();
  body.append("cv", cv);
  body.append("level", level);
  body.append("job_description", jobDescription);
  body.append("language", language);
  return (await send("/api/plans", { method: "POST", body })).json();
}

export async function createSession(planPass: SignedPass): Promise<{ token: string; url: string; room: string }> {
  return (await send("/api/session", json(planPass))).json();
}

export async function createReport(transcriptPass: SignedPass): Promise<Report> {
  return (await send("/api/report", json(transcriptPass))).json();
}

export async function reportPdf(r: Report): Promise<Blob> {
  return (await send("/api/report/pdf", json(r))).blob();
}
