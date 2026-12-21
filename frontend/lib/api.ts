// Client for the Haya backend (FastAPI, backend/app/api.py). The backend stores nothing:
// each call sends what it needs and gets the result back.
export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Level = "0-1" | "1-3" | "3-5" | "5+";
export type Verdict = "correct" | "partially_correct" | "incorrect" | "not_answered";

export interface Plan {
  role_title: string; level: Level; minutes: number; questions: string[]; keyterms: string[];
}
export interface Transcript {
  role_title: string; level: Level | null; questions: string[]; questions_asked: number;
  end_reason: string; started_at: string;
  turns: { speaker: "interviewer" | "candidate"; text: string; question_idx: number | null }[];
}
export interface Evaluation {
  question: string; answer_summary: string; verdict: Verdict;
  evidence: string[]; explanation: string; ideal_answer: string;
}
export interface Report {
  interview: { role_title: string; level: Level | null; started_at: string;
               questions_total: number; questions_answered: number; end_reason: string };
  overall: { summary: string; strengths: string[]; weak_areas: string[]; structure_feedback: string };
  evaluations: Evaluation[];
}

async function send(path: string, init: RequestInit): Promise<Response> {
  const res = await fetch(`${API_URL}${path}`, init);
  if (!res.ok) {
    let msg = `Something went wrong (${res.status}).`;
    try { const d = (await res.json()).detail; if (typeof d === "string") msg = d; } catch {}
    throw new Error(msg);
  }
  return res;
}
const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
});

export async function createPlan(cv: File, level: Level, jobDescription: string): Promise<Plan> {
  const body = new FormData();
  body.append("cv", cv);
  body.append("level", level);
  body.append("job_description", jobDescription);
  return (await send("/api/plans", { method: "POST", body })).json();
}

export async function createSession(plan: Plan): Promise<{ token: string; url: string; room: string }> {
  return (await send("/api/session", json(plan))).json();
}

export async function createReport(t: Transcript): Promise<Report> {
  return (await send("/api/report", json(t))).json();
}

export async function reportPdf(r: Report): Promise<Blob> {
  return (await send("/api/report/pdf", json(r))).blob();
}
