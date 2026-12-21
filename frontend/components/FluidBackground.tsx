"use client";

import { useEffect, useRef } from "react";
import { fluidSimulation } from "@/lib/fluid";
import { registerFluid, setFluidMode } from "@/lib/fluidStore";

/** Full-screen ink fluid behind every page. Falls back to a still gradient when the
 *  user prefers reduced motion or WebGL isn't available. */
export default function FluidBackground() {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const fallbackRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const showFallback = () => {
      canvas.style.display = "none";
      if (fallbackRef.current) fallbackRef.current.style.display = "block";
    };
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      showFallback();
      return;
    }
    // Start in the right mode for the page being opened, so the first frame is right
    // (pages also set it themselves, but slightly later).
    const path = window.location.pathname;
    const mode = path.startsWith("/report") ? "calm" : path.startsWith("/interview") ? "interview" : "hero";
    setFluidMode(mode);
    try {
      const c = fluidSimulation(canvas, mode);
      registerFluid(c);
      return () => {
        registerFluid(null);
        c.destroy();
      };
    } catch {
      showFallback();
    }
  }, []);

  return (
    <>
      <canvas ref={canvasRef} aria-hidden="true" className="fluid-canvas" />
      <div ref={fallbackRef} aria-hidden="true" className="fluid-fallback" style={{ display: "none" }} />
      <div aria-hidden="true" className="scrim" />
      <style>{`
        .fluid-canvas, .fluid-fallback {
          position: fixed; inset: 0; width: 100%; height: 100%; z-index: 0; pointer-events: none;
        }
        .fluid-fallback {
          background:
            radial-gradient(40% 50% at 30% 40%, rgba(62,230,255,.25), transparent 70%),
            radial-gradient(40% 50% at 70% 60%, rgba(255,79,216,.22), transparent 70%),
            radial-gradient(50% 60% at 50% 50%, rgba(155,123,255,.18), transparent 70%),
            var(--hero-base);
        }
      `}</style>
    </>
  );
}
