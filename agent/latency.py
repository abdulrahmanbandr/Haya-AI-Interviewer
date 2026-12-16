"""Per-turn latency logging for the interview agent.

Usage in main.py, inside entrypoint, after creating the session:

    from latency import attach_metrics
    attach_metrics(session, ctx)

Logs numbers only, never transcript content (privacy rule from the plan).

Per turn (one agent reply, keyed by speech_id):
  eou   end of user speech -> turn detector decided the user is done
  stt   end of user speech -> final transcript ready
  llm   LLM time to first token
  tts   TTS time to first audio byte
  total eou + llm + tts: rough "user stops talking -> agent starts talking".
        With preemptive generation the real gap can be smaller.
"""

import logging
import statistics
from dataclasses import dataclass, field

from livekit.agents import AgentSession, JobContext, MetricsCollectedEvent, metrics

logger = logging.getLogger("latency")

STAGES = ("eou", "stt", "llm", "tts", "total")


@dataclass
class _Turn:
    eou: float | None = None
    stt: float | None = None
    llm: float | None = None
    tts: float | None = None

    def total(self) -> float | None:
        if None in (self.eou, self.llm, self.tts):
            return None
        return self.eou + self.llm + self.tts


@dataclass
class LatencyTracker:
    turns: dict[str, _Turn] = field(default_factory=dict)
    done: list[dict[str, float | None]] = field(default_factory=list)

    def on_metrics(self, ev: MetricsCollectedEvent) -> None:
        m = ev.metrics
        sid = getattr(m, "speech_id", None)
        if sid is None:
            return
        turn = self.turns.setdefault(sid, _Turn())

        if isinstance(m, metrics.EOUMetrics):
            turn.eou = m.end_of_utterance_delay
            turn.stt = m.transcription_delay
        elif isinstance(m, metrics.LLMMetrics) and turn.llm is None and not m.cancelled:
            turn.llm = m.ttft
        elif isinstance(m, metrics.TTSMetrics) and turn.tts is None and not m.cancelled:
            turn.tts = m.ttfb
            self._finish(sid)

    def _finish(self, sid: str) -> None:
        turn = self.turns.pop(sid)
        row = {"eou": turn.eou, "stt": turn.stt, "llm": turn.llm, "tts": turn.tts, "total": turn.total()}
        self.done.append(row)
        logger.info("turn %d  %s", len(self.done), "  ".join(f"{k}={_ms(v)}" for k, v in row.items()))

    async def log_summary(self) -> None:
        if not self.done:
            logger.info("no completed turns")
            return
        lines = [f"summary over {len(self.done)} turns (ms)", f"  {'stage':<6}{'p50':>8}{'p95':>8}{'max':>8}"]
        for stage in STAGES:
            vals = sorted(r[stage] for r in self.done if r[stage] is not None)
            if not vals:
                continue
            lines.append(f"  {stage:<6}{_ms(_pct(vals, 50)):>8}{_ms(_pct(vals, 95)):>8}{_ms(vals[-1]):>8}")
        logger.info("\n".join(lines))


def _pct(sorted_vals: list[float], p: int) -> float:
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    return statistics.quantiles(sorted_vals, n=100, method="inclusive")[p - 1]


def _ms(v: float | None) -> str:
    return "-" if v is None else f"{v * 1000:.0f}"


def attach_metrics(session: AgentSession, ctx: JobContext) -> LatencyTracker:
    tracker = LatencyTracker()
    session.on("metrics_collected", tracker.on_metrics)
    ctx.add_shutdown_callback(tracker.log_summary)
    return tracker
