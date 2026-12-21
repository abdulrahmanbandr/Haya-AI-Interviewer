// The current interview, kept only in this tab's memory. It survives moving between pages
// but not a refresh or closing the tab: Haya stores nothing anywhere else.
import type { Plan, Report, Transcript } from "./api";

export const session: { plan?: Plan; transcript?: Transcript; report?: Report } = {};

export function startNew(plan: Plan) {
  session.plan = plan;
  session.transcript = undefined;
  session.report = undefined;
}
