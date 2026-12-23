"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  createAudioAnalyser, createLocalAudioTrack, ParticipantKind, Room, RoomEvent, Track,
  type Participant, type RemoteAudioTrack, type RemoteTrack,
} from "livekit-client";
import Brand from "@/components/Brand";
import { Reveal } from "@/components/Reveal";
import { ApiError, createSession, type Plan, type SignedPass } from "@/lib/api";
import { setFluidMode, setFluidVoice } from "@/lib/fluidStore";
import { session } from "@/lib/session";

type Phase = "intro" | "connecting" | "live" | "ending" | "error" | "missing";

const TRANSCRIPT_TOPIC = "haya.transcript"; // the agent sends the transcript here at the end
const TRANSCRIPT_WAIT_MS = 10_000;

const STATUS: Record<string, string> = {
  speaking: "Haya is speaking",
  thinking: "Haya is thinking",
  listening: "Your turn — take your time",
  initializing: "Haya is joining…",
};

export default function InterviewPage() {
  const router = useRouter();
  const [plan, setPlan] = useState<Plan | null>(null);
  const [phase, setPhase] = useState<Phase>("intro");
  const [error, setError] = useState("");
  const [agentState, setAgentState] = useState("initializing");
  const [question, setQuestion] = useState<{ n: number; total: number } | null>(null);
  const [greeted, setGreeted] = useState(false); // Haya has started speaking
  const [soundBlocked, setSoundBlocked] = useState(false); // the browser wants a tap first
  const [muted, setMuted] = useState(false);
  const [elapsed, setElapsed] = useState(0);

  const roomRef = useRef<Room | null>(null);
  const agentId = useRef<string | null>(null);
  const agentLevel = useRef<() => number>(() => 0);
  const userLevel = useRef<() => number>(() => 0);
  const cleanups = useRef<(() => void)[]>([]);
  const endingRef = useRef(false);
  const mountedRef = useRef(false);
  const agentAudio = useRef(false);
  const readySent = useRef(false);
  const transcriptRef = useRef<SignedPass | null>(null);
  const gotTranscript = useRef<() => void>(() => {});

  // The plan lives only in this tab's memory: after a refresh there is nothing to resume.
  useEffect(() => {
    setFluidMode("interview");
    Promise.resolve(session.plan).then((p) => (p ? setPlan(p) : setPhase("missing")));
  }, []);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cleanups.current.forEach((c) => c());
      cleanups.current = [];
      roomRef.current?.disconnect();
      setFluidVoice(0, 0);
    };
  }, []);

  /** Wrap up: get the transcript from the agent (asking it to stop if the candidate pressed
   *  End), leave the room, and open the report. */
  const finish = useCallback(async (byCandidate: boolean) => {
    if (endingRef.current || !mountedRef.current) return;
    endingRef.current = true;
    setPhase("ending");
    setFluidVoice(0, 0);
    const room = roomRef.current;
    const arrived = new Promise<void>((resolve) => {
      if (transcriptRef.current) resolve();
      gotTranscript.current = resolve;
    });
    if (byCandidate && room && agentId.current) {
      room.localParticipant
        .performRpc({ destinationIdentity: agentId.current, method: "haya.end", payload: "" })
        .catch(() => {}); // the transcript stream below is what matters
    }
    await Promise.race([arrived, new Promise((r) => setTimeout(r, TRANSCRIPT_WAIT_MS))]);
    room?.disconnect();
    session.transcript = transcriptRef.current ?? undefined;
    session.grading = undefined;
    if (mountedRef.current) router.push("/report");
  }, [router]);

  // Timer
  useEffect(() => {
    if (phase !== "live") return;
    const start = Date.now();
    const t = setInterval(() => setElapsed(Math.floor((Date.now() - start) / 1000)), 1000);
    return () => clearInterval(t);
  }, [phase]);

  // Voice levels → fluid (cyan for Haya, magenta for the candidate)
  useEffect(() => {
    if (phase !== "live") return;
    let raf = 0, a = 0, u = 0;
    const tick = () => {
      a = a * 0.8 + Math.min(1, agentLevel.current() * 3) * 0.2;
      u = u * 0.8 + Math.min(1, userLevel.current() * 3) * 0.2;
      setFluidVoice(a, u);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [phase]);

  /** Tell Haya to greet, once her sound can really be heard. The agent may still be
   *  setting up, so try again until it answers. */
  async function sendReady(room: Room) {
    if (readySent.current || !agentAudio.current || !agentId.current) return;
    if (!room.canPlaybackAudio) { setSoundBlocked(true); return; }
    setSoundBlocked(false);
    readySent.current = true;
    for (let i = 0; i < 20 && mountedRef.current && roomRef.current === room; i++) {
      try {
        await room.localParticipant.performRpc({ destinationIdentity: agentId.current, method: "haya.ready", payload: "" });
        return;
      } catch { await new Promise((r) => setTimeout(r, 500)); }
    }
  }

  async function start() {
    if (!plan) return;
    setPhase("connecting");
    setError("");
    const room = new Room({ adaptiveStream: false, dynacast: false });
    roomRef.current = room;
    endingRef.current = false;
    transcriptRef.current = null;
    agentId.current = null;
    agentAudio.current = false;
    readySent.current = false;
    room.startAudio().catch(() => {}); // unlock sound now, while the browser still counts this as a click
    try {
      // Microphone first: Haya only joins once the permission prompt is out of the way
      // (and headphones have switched to call mode).
      const mic = await createLocalAudioTrack();
      cleanups.current.push(() => mic.stop());
      if (!session.planPass) throw new Error("no plan pass");
      const { token, url } = await createSession(session.planPass);

      const isAgent = (p: Participant) => p.kind === ParticipantKind.AGENT;
      const readAgent = (p: Participant) => {
        agentId.current = p.identity;
        const a = p.attributes;
        if (a["lk.agent.state"]) setAgentState(a["lk.agent.state"]);
        if (a["lk.agent.state"] === "speaking") setGreeted(true);
        if (a.question && a.total) setQuestion({ n: Number(a.question), total: Number(a.total) });
      };

      room.registerTextStreamHandler(TRANSCRIPT_TOPIC, async (reader) => {
        try {
          transcriptRef.current = JSON.parse(await reader.readAll());
          gotTranscript.current();
        } catch { /* malformed: the report page will say there is nothing to grade */ }
      });

      room
        .on(RoomEvent.TrackSubscribed, (track: RemoteTrack, _pub, participant) => {
          if (track.kind !== Track.Kind.Audio) return;
          const el = track.attach();
          el.style.display = "none";
          document.body.appendChild(el);
          cleanups.current.push(() => { track.detach(); el.remove(); });
          if (isAgent(participant)) {
            const an = createAudioAnalyser(track as RemoteAudioTrack, { cloneTrack: true });
            agentLevel.current = an.calculateVolume;
            cleanups.current.push(() => { an.cleanup(); });
            agentId.current = participant.identity;
            agentAudio.current = true;
            sendReady(room);
          }
        })
        .on(RoomEvent.AudioPlaybackStatusChanged, () => sendReady(room))
        .on(RoomEvent.ParticipantAttributesChanged, (_c, p) => { if (isAgent(p)) readAgent(p); })
        .on(RoomEvent.ParticipantConnected, (p) => { if (isAgent(p)) readAgent(p); })
        .on(RoomEvent.ParticipantDisconnected, (p) => { if (isAgent(p)) finish(false); })
        .on(RoomEvent.Disconnected, () => finish(false));

      await room.connect(url, token);
      await room.localParticipant.publishTrack(mic, { source: Track.Source.Microphone });
      const an = createAudioAnalyser(mic, { cloneTrack: true });
      userLevel.current = an.calculateVolume;
      cleanups.current.push(() => { an.cleanup(); });
      room.remoteParticipants.forEach((p) => { if (isAgent(p)) readAgent(p); });
      setPhase("live");
    } catch (e) {
      const denied = e instanceof Error && /permission|denied|NotAllowed/i.test(e.message + e.name);
      setError(denied
        ? "Haya needs your microphone. Allow it in your browser and try again."
        : e instanceof ApiError ? e.message // e.g. "already had your free interview", "busy"
        : "Couldn't start the interview. Check your connection and try again.");
      setPhase("error");
      room.removeAllListeners(); // a failed start is not a finished interview
      room.disconnect();
      roomRef.current = null;
      cleanups.current.forEach((c) => c());
      cleanups.current = [];
    }
  }

  async function toggleMute() {
    const room = roomRef.current;
    if (!room) return;
    await room.localParticipant.setMicrophoneEnabled(muted);
    setMuted(!muted);
  }

  const mm = String(Math.floor(elapsed / 60));
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <main className="iv">
      <Reveal as="header" delay={100} fromTop className="iv-nav"><Brand /></Reveal>

      <div className="iv-center">
        {phase === "missing" ? (
          <Reveal delay={200} className="card glass">
            <h1>Start a new interview</h1>
            <p className="meta">Haya keeps nothing, so a refresh clears the interview. Upload your CV to begin again.</p>
            <Link className="pill" href="/#start">Upload your CV</Link>
          </Reveal>
        ) : phase === "intro" || phase === "connecting" ? (
          <Reveal delay={200} className="card glass">
            <p className="badge glass">Your interview is ready</p>
            <h1>{plan?.role_title ?? "…"}</h1>
            {plan && <p className="meta">{plan.questions.length} questions · about {Math.round(plan.minutes)} minutes{plan.language === "ar" && " · in Arabic"}</p>}
            <ul className="tips">
              <li>Use headphones and find a quiet room.</li>
              <li>Take your time — pausing to think is fine.</li>
              <li>Say {plan?.language === "ar" ? <bdi lang="ar">«مع السلامة»</bdi> : "“goodbye”"} or press End any time to finish early.</li>
            </ul>
            <button className="pill" onClick={start} disabled={!plan || phase === "connecting"}>
              {phase === "connecting" ? "Connecting…" : "Start interview"}
            </button>
          </Reveal>
        ) : phase === "live" ? (
          <div className="live">
            <p className="badge glass">{question ? `Question ${question.n} of ${question.total}` : "Introduction"}</p>
            <h1 className={`status ${greeted ? agentState : ""}`} aria-live="polite">
              {soundBlocked ? "Sound is off" : greeted ? STATUS[agentState] ?? "Listening" : STATUS.initializing}
            </h1>
            {soundBlocked && (
              <button className="pill" onClick={() => roomRef.current?.startAudio().then(() => roomRef.current && sendReady(roomRef.current))}>
                Tap to hear Haya
              </button>
            )}
            <p className="legend"><span className="dot cyan" /> Haya&nbsp;&nbsp;&nbsp;<span className="dot magenta" /> You</p>
          </div>
        ) : phase === "ending" ? (
          <div className="live">
            <h1 className="status">That’s the interview</h1>
            <p className="legend">Preparing your report…</p>
          </div>
        ) : (
          <div className="card glass">
            <h1>Something went wrong</h1>
            <p className="meta">{error}</p>
            <button className="pill" onClick={start}>Try again</button>
          </div>
        )}
      </div>

      {phase === "live" && (
        <footer className="controls">
          <span className="timer glass">{mm}:{ss}</span>
          <button className="pill ghost" onClick={toggleMute} aria-pressed={muted}>{muted ? "Unmute" : "Mute"}</button>
          <button className="pill" onClick={() => finish(true)}>End interview</button>
        </footer>
      )}

      <style>{`
        .iv { position: relative; z-index: 10; min-height: 100lvh; display: flex; flex-direction: column;
              align-items: center; justify-content: center; padding: 0 1.25rem; text-align: center; }
        .iv-nav { position: absolute; top: 0; inset-inline: 0; padding: 1.25rem; display: flex; }
        .iv-center { width: 100%; display: flex; justify-content: center; }
        .card { width: 100%; max-width: 30rem; border-radius: 1.75rem; padding: 2rem 1.75rem;
                display: flex; flex-direction: column; align-items: center; gap: 1rem; background: rgba(10,12,26,.55); }
        .card h1 { font-size: 1.75rem; font-weight: 500; letter-spacing: -0.02em; line-height: 1.15; }
        .meta { color: var(--body-muted); line-height: 1.5; }
        .tips { list-style: none; padding: 0; color: var(--body-muted); font-size: 0.9rem; line-height: 1.9; }
        .tips li::before { content: "·  "; color: var(--cyan); }
        .live { display: flex; flex-direction: column; align-items: center; gap: 1.25rem; }
        .status { font-size: 2.25rem; font-weight: 500; letter-spacing: -0.02em; line-height: 1.1;
                  transition: color 400ms var(--ease-entrance); }
        .status.speaking { color: #bff6ff; }
        .status.listening { color: #ffd6f5; }
        .legend { color: var(--body-muted); font-size: 0.85rem; display: flex; align-items: center; gap: 0.3rem; }
        .dot { display: inline-block; width: 0.55rem; height: 0.55rem; border-radius: 50%; }
        .dot.cyan { background: var(--cyan); } .dot.magenta { background: var(--magenta); }
        .controls { position: absolute; bottom: 0; inset-inline: 0; padding: 1.5rem; display: flex;
                    justify-content: center; align-items: center; gap: 0.75rem; }
        .timer { height: 2.5rem; display: inline-flex; align-items: center; padding: 0 1rem; border-radius: 9999px;
                 font-variant-numeric: tabular-nums; color: var(--body-muted); font-size: 0.9rem; }
        @media (min-width: 640px) {
          .iv-nav { padding: 1.75rem 2.5rem; }
          .status { font-size: 3.25rem; }
          .card h1 { font-size: 2.1rem; }
        }
      `}</style>
    </main>
  );
}
