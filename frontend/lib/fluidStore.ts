// One fluid background lives in the root layout and survives page changes.
// Pages steer it through these functions.
import type { FluidController, FluidMode } from "./fluid";

let controller: FluidController | null = null;
let pendingMode: FluidMode = "hero";

export function registerFluid(c: FluidController | null) {
  controller = c;
  c?.setMode(pendingMode);
}

export function setFluidMode(mode: FluidMode) {
  pendingMode = mode;
  controller?.setMode(mode);
}

export function setFluidVoice(agent: number, user: number) {
  controller?.setVoice(agent, user);
}
