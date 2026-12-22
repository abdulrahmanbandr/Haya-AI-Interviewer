// The current interview, kept only in this tab's memory. It survives moving between pages
// but not a refresh or closing the tab: Haya stores nothing anywhere else.
import { createReport, type Plan, type Report, type SignedPass } from "./api";

export const session: {
  plan?: Plan;
  planPass?: SignedPass;        // from the API: lets this exact plan start a call
  transcript?: SignedPass;      // from the agent: lets this exact interview be graded
  grading?: Promise<Report>;
} = {};

export function startNew(plan: Plan, planPass: SignedPass) {
  Object.assign(session, { plan, planPass, transcript: undefined, grading: undefined });
}

/** Grade once per interview, however many times the report page asks. */
export function gradeOnce(): Promise<Report> {
  if (!session.grading && session.transcript) {
    session.grading = createReport(session.transcript);
    session.grading.catch(() => { session.grading = undefined; }); // allow a retry after a failure
  }
  return session.grading ?? Promise.reject(new Error("There is no interview to grade."));
}
