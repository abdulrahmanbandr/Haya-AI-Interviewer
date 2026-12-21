"use client";

import { useEffect } from "react";
import { setFluidMode } from "@/lib/fluidStore";

/** Puts the background fluid in full "hero" energy on the landing page. */
export default function LandingMode() {
  useEffect(() => setFluidMode("hero"), []);
  return null;
}
