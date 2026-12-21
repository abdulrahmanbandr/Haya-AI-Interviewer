"use client";

import { useEffect, useState, type CSSProperties, type ReactNode } from "react";

/** true once `delay` ms have passed after mount (drives the staggered entrance). */
export function useEntered(delay: number) {
  const [on, setOn] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setOn(true), delay);
    return () => clearTimeout(t);
  }, [delay]);
  return on;
}

/** A block that fades and slides in after `delay` ms. */
export function Reveal({ delay, fromTop, as: Tag = "div", className = "", style, children }: {
  delay: number; fromTop?: boolean; as?: "div" | "header" | "footer" | "p" | "section";
  className?: string; style?: CSSProperties; children: ReactNode;
}) {
  const on = useEntered(delay);
  return (
    <Tag className={`reveal ${fromTop ? "from-top" : ""} ${on ? "in" : ""} ${className}`} style={style}>
      {children}
    </Tag>
  );
}

/** Text revealed word by word. */
export function Words({ text, delay, stagger, duration, rise, as: Tag = "span", className = "" }: {
  text: string; delay: number; stagger: number; duration: number; rise: number;
  as?: "h1" | "h2" | "p" | "span"; className?: string;
}) {
  const on = useEntered(0);
  const words = text.split(" ");
  return (
    <Tag className={className} aria-label={text}>
      {words.map((w, i) => (
        <span
          key={i}
          aria-hidden="true"
          className={`word ${on ? "in" : ""}`}
          style={{
            transform: `translateY(${rise}px)`,
            transitionDuration: `${duration}ms`,
            transitionDelay: `${delay + i * stagger}ms`,
          }}
        >
          {w}
          {i < words.length - 1 ? "\u00a0" : ""}
        </span>
      ))}
    </Tag>
  );
}
