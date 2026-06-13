"use client";

import { useState, useRef, useEffect, useCallback } from "react";

const API = "http://localhost:8000";
const USER_ID = 1;
const WAKE = "jarvis";
const THRESH = 14;
const SILENCE_MS = 900;

function getAudioMime(): string {
  const types = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg"];
  for (const t of types) { try { if (MediaRecorder.isTypeSupported(t)) return t; } catch {} }
  return "";
}

const BOOT = [
  "J.A.R.V.I.S v4.0 — NVIDIA NIM",
  "NEURAL CORE .......... ONLINE",
  "MEMORY LAYER ......... READY",
  "TOOL SUITE ........... LOADED",
  "VISION SYSTEMS ....... ACTIVE",
  "GOOD DAY, SIR.",
];

type Role = "user" | "assistant" | "system";
interface Msg { role: Role; content: string; }
type HudState = "idle" | "listening" | "thinking" | "speaking" | "recording";

export default function Page() {
  const [history, setHistory]     = useState<Msg[]>([]);
  const [input, setInput]         = useState("");
  const [busy, setBusy]           = useState(false);
  const [status, setStatus]       = useState("ONLINE");
  const [speakOn, setSpeakOn]     = useState(false);
  const [recording, setRecording] = useState(false);
  const [alwaysOn, setAlwaysOn]   = useState(false);
  const [wakeOn, setWakeOn]       = useState(false);
  const [camOpen, setCamOpen]     = useState(false);
  const [doc, setDoc]             = useState<{ name: string; text: string } | null>(null);
  const [booted, setBooted]       = useState(false);
  const [bootIdx, setBootIdx]     = useState(0);
  const [time, setTime]           = useState("");
  const [liveOn, setLiveOn]       = useState(false);   // Gemini Live real-time voice
  const [liveAvail, setLiveAvail] = useState(false);

  const bottomRef     = useRef<HTMLDivElement>(null);
  const videoRef      = useRef<HTMLVideoElement>(null);
  const camStreamRef  = useRef<MediaStream | null>(null);
  const pttRef        = useRef<MediaRecorder | null>(null);
  const pttChunks     = useRef<Blob[]>([]);
  const busyRef       = useRef(false);
  const playingRef    = useRef(false);
  const audioRef      = useRef<HTMLAudioElement | null>(null);
  const wakeRef       = useRef(false);
  const stopRef       = useRef<() => void>(() => {});
  const askRef        = useRef<(q: string) => void>(() => {});
  const liveWsRef     = useRef<WebSocket | null>(null);
  const liveCtxInRef  = useRef<AudioContext | null>(null);
  const liveCtxOutRef = useRef<AudioContext | null>(null);
  const livePlayTime  = useRef(0);
  const liveStreamRef = useRef<MediaStream | null>(null);
  const liveProcRef   = useRef<ScriptProcessorNode | null>(null);

  // shared values the canvas reads each frame (refs avoid re-renders)
  const canvasRef     = useRef<HTMLCanvasElement>(null);
  const audioLevelRef = useRef(0);          // 0..1
  const hudStateRef   = useRef<HudState>("idle");

  useEffect(() => { busyRef.current = busy; }, [busy]);
  useEffect(() => { wakeRef.current = wakeOn; }, [wakeOn]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: "smooth" }); }, [history, busy]);

  // derive HUD state
  useEffect(() => {
    if (recording) hudStateRef.current = "recording";
    else if (busy) hudStateRef.current = "thinking";
    else if (playingRef.current) hudStateRef.current = "speaking";
    else if (alwaysOn) hudStateRef.current = "listening";
    else hudStateRef.current = "idle";
  }, [recording, busy, alwaysOn]);

  /* ── boot ── */
  useEffect(() => {
    let i = 0;
    const iv = setInterval(() => {
      setBootIdx(i++);
      if (i >= BOOT.length) { clearInterval(iv); setTimeout(() => setBooted(true), 500); }
    }, 320);
    return () => clearInterval(iv);
  }, []);

  /* ── check Gemini Live availability ── */
  useEffect(() => {
    fetch(`${API}/voice/live/status`).then(r => r.json())
      .then(d => setLiveAvail(!!d.available)).catch(() => setLiveAvail(false));
  }, []);

  /* ── clock ── */
  useEffect(() => {
    const tick = () => setTime(new Date().toLocaleTimeString("de-DE", { hour: "2-digit", minute: "2-digit", second: "2-digit" }));
    tick(); const iv = setInterval(tick, 1000); return () => clearInterval(iv);
  }, []);

  /* ── CANVAS reactive arc-reactor ── */
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d")!;
    let raf = 0, tick = 0;
    let scale = 1, tgtScale = 1, halo = 55, tgtHalo = 55, lastT = performance.now();
    let rings = [0, 120, 240], scan = 0, scan2 = 180;
    let pulses: number[] = [0, 60, 120];
    let particles: number[][] = [];
    let blink = true, blinkTick = 0;
    const COL = { pri: "0,212,255", acc: "255,107,0", green: "0,255,136", red: "255,51,85" };

    function resize() {
      const dpr = window.devicePixelRatio || 1;
      const r = canvas.getBoundingClientRect();
      canvas.width = r.width * dpr; canvas.height = r.height * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    resize();
    window.addEventListener("resize", resize);

    function draw() {
      tick++;
      const st = hudStateRef.current;
      const speaking = st === "speaking";
      const recording = st === "recording";
      const listening = st === "listening";
      const thinking  = st === "thinking";
      const active = speaking || recording;
      const muted = false;
      const lvl = audioLevelRef.current; // 0..1

      const r = canvas.getBoundingClientRect();
      const W = r.width, H = r.height, cx = W / 2, cy = H / 2, fw = Math.min(W, H);
      const baseColor = recording ? COL.red : listening ? COL.green : thinking ? COL.acc : COL.pri;

      const now = performance.now();
      if (now - lastT > (active ? 110 : 460)) {
        if (active) { tgtScale = 1.06 + Math.random() * 0.08; tgtHalo = 145 + Math.random() * 45; }
        else if (listening) { tgtScale = 1.0 + lvl * 0.12; tgtHalo = 55 + lvl * 130; }
        else if (thinking) { tgtScale = 1.01 + Math.random() * 0.03; tgtHalo = 90 + Math.random() * 40; }
        else { tgtScale = 1.001 + Math.random() * 0.008; tgtHalo = 48 + Math.random() * 20; }
        lastT = now;
      }
      // listening reacts instantly to live audio
      if (listening) { tgtHalo = 55 + lvl * 150; tgtScale = 1.0 + lvl * 0.14; }

      const sp = active ? 0.34 : 0.14;
      scale += (tgtScale - scale) * sp;
      halo  += (tgtHalo - halo) * sp;

      const speeds = active ? [1.3, -0.9, 2.0] : thinking ? [0.9, -0.6, 1.3] : [0.5, -0.32, 0.85];
      for (let i = 0; i < 3; i++) rings[i] = (rings[i] + speeds[i]) % 360;
      scan  = (scan + (active ? 3 : 1.3)) % 360;
      scan2 = (scan2 + (active ? -2 : -0.75) + 360) % 360;

      const lim = fw * 0.74, pspd = active ? 4.2 : 2.0;
      pulses = pulses.map(p => p + pspd).filter(p => p < lim);
      if (pulses.length < 3 && Math.random() < (active ? 0.07 : 0.025)) pulses.push(0);

      // particles during speech
      if (speaking && Math.random() < 0.3) {
        const ang = Math.random() * Math.PI * 2, rs = fw * 0.28;
        particles.push([cx + Math.cos(ang) * rs, cy + Math.sin(ang) * rs, Math.cos(ang) * (0.9 + Math.random() * 1.5), Math.sin(ang) * (0.9 + Math.random() * 1.5) - 0.4, 1]);
      }
      particles = particles.map(p => [p[0] + p[2], p[1] + p[3], p[2] * 0.97, p[3] * 0.97, p[4] - 0.028]).filter(p => p[4] > 0);

      blinkTick++; if (blinkTick >= 38) { blink = !blink; blinkTick = 0; }

      // ── paint ──
      ctx.clearRect(0, 0, W, H);

      // grid dots
      ctx.fillStyle = `rgba(${COL.pri},0.05)`;
      for (let x = 0; x < W; x += 42) for (let y = 0; y < H; y += 42) ctx.fillRect(x, y, 1, 1);

      const rFace = fw * 0.30;

      // halo
      for (let i = 0; i < 10; i++) {
        const rr = rFace * (1.8 - i * 0.08), frc = 1 - i / 10;
        ctx.strokeStyle = `rgba(${baseColor},${Math.max(0, halo * 0.0009 * frc)})`;
        ctx.lineWidth = 1.5; ctx.beginPath(); ctx.arc(cx, cy, rr, 0, Math.PI * 2); ctx.stroke();
      }
      // pulse rings
      for (const pr of pulses) {
        const a = Math.max(0, 0.9 * (1 - pr / lim));
        ctx.strokeStyle = `rgba(${baseColor},${a})`; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(cx, cy, pr, 0, Math.PI * 2); ctx.stroke();
      }
      // spinning arc rings
      const ringDefs = [[0.46, 3, 115, 78], [0.385, 2, 78, 55], [0.31, 1, 56, 40]];
      ringDefs.forEach((d, idx) => {
        const ringR = fw * d[0], aVal = Math.max(0, Math.min(1, halo / 255 * (1 - idx * 0.18)));
        ctx.strokeStyle = `rgba(${baseColor},${aVal})`; ctx.lineWidth = d[1];
        let ang = rings[idx];
        while (ang < rings[idx] + 360) {
          ctx.beginPath();
          ctx.arc(cx, cy, ringR, ang * Math.PI / 180, (ang + d[2]) * Math.PI / 180);
          ctx.stroke();
          ang += d[2] + d[3];
        }
      });
      // scanners
      const sr = fw * 0.49, sa = Math.min(1, halo / 170), ex = active ? 75 : 44;
      ctx.strokeStyle = `rgba(${baseColor},${sa})`; ctx.lineWidth = 2.5;
      ctx.beginPath(); ctx.arc(cx, cy, sr, scan * Math.PI / 180, (scan + ex) * Math.PI / 180); ctx.stroke();
      ctx.strokeStyle = `rgba(${COL.acc},${sa * 0.5})`; ctx.lineWidth = 1.5;
      ctx.beginPath(); ctx.arc(cx, cy, sr, scan2 * Math.PI / 180, (scan2 + ex) * Math.PI / 180); ctx.stroke();

      // tick marks
      const tOut = fw * 0.495, tInBase = fw * 0.472;
      ctx.strokeStyle = `rgba(${COL.pri},0.55)`; ctx.lineWidth = 1;
      for (let deg = 0; deg < 360; deg += 10) {
        const rad = deg * Math.PI / 180, tIn = deg % 30 === 0 ? tInBase : tInBase + 6;
        ctx.beginPath();
        ctx.moveTo(cx + tOut * Math.cos(rad), cy - tOut * Math.sin(rad));
        ctx.lineTo(cx + tIn * Math.cos(rad), cy - tIn * Math.sin(rad));
        ctx.stroke();
      }
      // crosshair
      const chR = fw * 0.51, gap = fw * 0.16;
      ctx.strokeStyle = `rgba(${COL.pri},${halo / 255 * 0.5})`; ctx.lineWidth = 1;
      [[-1, 0], [1, 0], [0, -1], [0, 1]].forEach(([dx, dy]) => {
        ctx.beginPath();
        ctx.moveTo(cx + dx * chR, cy + dy * chR);
        ctx.lineTo(cx + dx * gap, cy + dy * gap);
        ctx.stroke();
      });
      // corner brackets
      const bl = 24, half = fw / 2;
      ctx.strokeStyle = `rgba(${COL.pri},0.82)`; ctx.lineWidth = 2;
      [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sy]) => {
        const bx = cx + sx * half, by = cy + sy * half;
        ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(bx - sx * bl, by); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(bx, by); ctx.lineTo(bx, by - sy * bl); ctx.stroke();
      });

      // center core
      const coreR = fw * 0.16 * scale;
      const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, coreR);
      if (recording) { grad.addColorStop(0, "rgba(255,160,160,0.95)"); grad.addColorStop(1, "rgba(255,40,60,0.15)"); }
      else if (listening) { grad.addColorStop(0, "rgba(180,255,210,0.9)"); grad.addColorStop(1, "rgba(0,255,136,0.12)"); }
      else if (thinking) { grad.addColorStop(0, "rgba(255,230,160,0.9)"); grad.addColorStop(1, "rgba(255,170,0,0.12)"); }
      else { grad.addColorStop(0, "rgba(180,245,255,0.92)"); grad.addColorStop(1, `rgba(${COL.pri},0.12)`); }
      ctx.fillStyle = grad; ctx.beginPath(); ctx.arc(cx, cy, coreR, 0, Math.PI * 2); ctx.fill();

      // inner core ring
      ctx.strokeStyle = `rgba(${baseColor},${Math.min(1, halo / 120)})`; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.arc(cx, cy, coreR * 1.25, 0, Math.PI * 2); ctx.stroke();

      // JARVIS text in core
      ctx.fillStyle = `rgba(${baseColor},${Math.min(1, halo / 90)})`;
      ctx.font = `bold ${Math.max(10, fw * 0.032)}px Orbitron, monospace`;
      ctx.textAlign = "center"; ctx.textBaseline = "middle";
      ctx.fillText("J.A.R.V.I.S", cx, cy);

      // particles
      for (const pt of particles) {
        ctx.fillStyle = `rgba(${COL.pri},${Math.max(0, pt[4])})`;
        ctx.beginPath(); ctx.arc(pt[0], pt[1], 2.3, 0, Math.PI * 2); ctx.fill();
      }

      // status text
      const sy = cy + fw * 0.40;
      let txt = "● ONLINE", col = COL.pri;
      if (recording) { txt = "● RECORDING"; col = COL.red; }
      else if (speaking) { txt = "● SPEAKING"; col = COL.acc; }
      else if (thinking) { txt = (blink ? "◈" : "◇") + " THINKING"; col = COL.acc; }
      else if (listening) { txt = (blink ? "●" : "○") + (wakeRef.current ? " WAKE WORD" : " LISTENING"); col = COL.green; }
      ctx.fillStyle = `rgba(${col},1)`;
      ctx.font = "bold 11px 'IBM Plex Mono', monospace";
      ctx.fillText(txt, cx, sy);

      // waveform
      const wy = sy + 26, N = 40, bw = Math.min(7, W / N);
      const wx0 = cx - (N * bw) / 2;
      for (let i = 0; i < N; i++) {
        let h: number, c: string;
        if (recording || speaking) { h = 3 + Math.random() * (8 + lvl * 30); c = h > 14 ? `rgba(${baseColor},0.95)` : `rgba(${baseColor},0.45)`; }
        else if (listening) { h = 3 + lvl * 28 * (0.5 + 0.5 * Math.sin(tick * 0.2 + i * 0.5)); c = `rgba(${COL.green},0.7)`; }
        else { h = 3 + 2 * Math.sin(tick * 0.09 + i * 0.6); c = `rgba(${COL.pri},0.3)`; }
        ctx.fillStyle = c;
        ctx.fillRect(wx0 + i * bw, wy + 18 - h, bw - 1, h);
      }

      raf = requestAnimationFrame(draw);
    }
    raf = requestAnimationFrame(draw);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); };
  }, []);

  /* ── TTS ── */
  const speak = useCallback(async (text: string) => {
    if (!speakOn || !text) return;
    try {
      const res = await fetch(`${API}/speak`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      if (!res.ok) return;
      const blob = await res.blob();
      const audio = new Audio(URL.createObjectURL(blob));
      playingRef.current = true; audioRef.current = audio;
      hudStateRef.current = "speaking";

      // analyse TTS playback for the waveform
      try {
        const ACtx = new (window.AudioContext || (window as any).webkitAudioContext)();
        const srcNode = ACtx.createMediaElementSource(audio);
        const an = ACtx.createAnalyser(); an.fftSize = 256;
        srcNode.connect(an); an.connect(ACtx.destination);
        const buf = new Uint8Array(an.frequencyBinCount);
        const pump = () => {
          if (!playingRef.current) { ACtx.close().catch(() => {}); return; }
          an.getByteFrequencyData(buf);
          let s = 0; for (let i = 0; i < buf.length; i++) s += buf[i];
          audioLevelRef.current = Math.min(1, s / buf.length / 128);
          requestAnimationFrame(pump);
        };
        pump();
      } catch {}

      audio.onended = () => { playingRef.current = false; audioRef.current = null; audioLevelRef.current = 0; };
      audio.onerror = () => { playingRef.current = false; audioRef.current = null; audioLevelRef.current = 0; };
      audio.play().catch(() => { playingRef.current = false; });
    } catch { playingRef.current = false; }
  }, [speakOn]);

  const stopSpeak = useCallback(() => {
    const a = audioRef.current; if (a) { try { a.pause(); } catch {} }
    audioRef.current = null; playingRef.current = false; audioLevelRef.current = 0;
  }, []);
  useEffect(() => { stopRef.current = stopSpeak; }, [stopSpeak]);

  const grabFrame = useCallback((): string | null => {
    const v = videoRef.current; if (!v || !camStreamRef.current) return null;
    const c = document.createElement("canvas");
    c.width = v.videoWidth || 640; c.height = v.videoHeight || 480;
    c.getContext("2d")!.drawImage(v, 0, 0, c.width, c.height);
    return c.toDataURL("image/jpeg", 0.85).split(",")[1];
  }, []);

  const ask = useCallback(async (text: string) => {
    const q = text.trim(); if (!q || busyRef.current) return;
    setBusy(true); hudStateRef.current = "thinking";
    const frame = camOpen ? grabFrame() : null;
    setHistory(h => [...h, { role: "user", content: (frame ? "[CAM] " : "") + q }]);
    setInput("");
    try {
      let reply = "";
      if (frame) {
        setStatus("SCANNING");
        const res = await fetch(`${API}/vision`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ image: frame, prompt: q }) });
        if (!res.ok) throw new Error(`Vision ${res.status}`);
        reply = (await res.json()).response ?? "";
      } else {
        setStatus("PROCESSING");
        const recent = history.slice(-4).map(m => `${m.role === "user" ? "Me" : "Jarvis"}: ${m.content}`).join("\n").slice(-600);
        const base = doc ? `Document "${doc.name}":\n${doc.text}\n\nQuestion: ${q}` : q;
        const message = recent ? `Context:\n${recent}\n\nNow: ${base}` : base;
        const res = await fetch(`${API}/agent/chat`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ message, user_id: USER_ID }) });
        if (!res.ok) throw new Error(`API ${res.status}`);
        reply = (await res.json()).response ?? "";
      }
      setHistory(h => [...h, { role: "assistant", content: reply }]);
      speak(reply);
    } catch (e) {
      setHistory(h => [...h, { role: "system", content: `ERROR: ${e instanceof Error ? e.message : String(e)}` }]);
    } finally { setBusy(false); setStatus("ONLINE"); }
  }, [camOpen, doc, grabFrame, speak, history]);
  useEffect(() => { askRef.current = ask; }, [ask]);

  const transcribeAndAsk = useCallback(async (blob: Blob) => {
    try {
      const form = new FormData(); form.append("audio", blob, "rec.webm");
      const res = await fetch(`${API}/transcribe`, { method: "POST", body: form });
      if (!res.ok) return;
      const text = ((await res.json()).text ?? "").trim();
      if (!text) return;
      let q = text;
      if (wakeRef.current) {
        // forgiving wake match: hey/ok/hi + jarvis (and common Whisper mishears), anywhere near the start
        const wakeRe = /^[^a-z]*((hey|ok|okay|hi|yo)[\s,]+)?(jarvis|jervis|jarvus|jarviss|travis|charvis)[\s,:.!?-]*/i;
        const m = q.match(wakeRe);
        if (!m) return;
        q = q.slice(m[0].length).trim();
        if (!q) { setStatus("YES?"); setTimeout(() => setStatus("ONLINE"), 800); return; }
      }
      askRef.current(q);
    } catch {}
  }, []);

  // Genuine hold-to-talk: press to start, release to stop. Cannot get stuck.
  const startPTT = useCallback(async () => {
    if (recording || liveOn) return;
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 16000 } }); }
    catch { setHistory(h => [...h, { role: "system", content: "Microphone access denied." }]); return; }
    const mime = getAudioMime();
    const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    pttChunks.current = [];
    try {
      const ACtx = new (window.AudioContext || (window as any).webkitAudioContext)();
      const srcN = ACtx.createMediaStreamSource(stream);
      const an = ACtx.createAnalyser(); an.fftSize = 256; srcN.connect(an);
      const buf = new Uint8Array(an.frequencyBinCount);
      const pump = () => {
        if (rec.state === "inactive") { ACtx.close().catch(() => {}); audioLevelRef.current = 0; return; }
        an.getByteFrequencyData(buf);
        let s = 0; for (let i = 0; i < buf.length; i++) s += buf[i];
        audioLevelRef.current = Math.min(1, s / buf.length / 128);
        requestAnimationFrame(pump);
      };
      pump();
    } catch {}
    rec.ondataavailable = e => { if (e.data.size) pttChunks.current.push(e.data); };
    rec.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      setRecording(false); setStatus("TRANSCRIBING");
      const blob = new Blob(pttChunks.current, { type: mime || "audio/webm" });
      await transcribeAndAsk(blob); setStatus("ONLINE");
    };
    rec.start(); pttRef.current = rec; setRecording(true); setStatus("RECORDING");
  }, [recording, liveOn, transcribeAndAsk]);

  const stopPTT = useCallback(() => {
    if (pttRef.current && pttRef.current.state !== "inactive") pttRef.current.stop();
  }, []);

  /* ── Gemini Live real-time voice ── */
  const stopLive = useCallback(() => {
    try { liveWsRef.current?.close(); } catch {}
    liveWsRef.current = null;
    try { liveProcRef.current?.disconnect(); } catch {}
    liveProcRef.current = null;
    liveStreamRef.current?.getTracks().forEach(t => t.stop());
    liveStreamRef.current = null;
    liveCtxInRef.current?.close().catch(() => {});
    liveCtxOutRef.current?.close().catch(() => {});
    liveCtxInRef.current = null; liveCtxOutRef.current = null;
    livePlayTime.current = 0;
    audioLevelRef.current = 0;
    setLiveOn(false); setStatus("ONLINE");
  }, []);

  const startLive = useCallback(async () => {
    if (liveOn) { stopLive(); return; }
    setStatus("CONNECTING");
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch { setHistory(h => [...h, { role: "system", content: "Microphone access denied." }]); setStatus("ONLINE"); return; }
    liveStreamRef.current = stream;

    const wsUrl = API.replace("http", "ws") + "/voice/live";
    const ws = new WebSocket(wsUrl);
    liveWsRef.current = ws;

    const ctxIn = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: 16000 });
    const ctxOut = new (window.AudioContext || (window as any).webkitAudioContext)({ sampleRate: 24000 });
    liveCtxInRef.current = ctxIn; liveCtxOutRef.current = ctxOut;
    if (ctxIn.state === "suspended") await ctxIn.resume();
    if (ctxOut.state === "suspended") await ctxOut.resume();

    ws.onopen = () => {
      const src = ctxIn.createMediaStreamSource(stream);
      const proc = ctxIn.createScriptProcessor(4096, 1, 1);
      liveProcRef.current = proc;
      src.connect(proc); proc.connect(ctxIn.destination);
      proc.onaudioprocess = (e) => {
        if (ws.readyState !== WebSocket.OPEN) return;
        const input = e.inputBuffer.getChannelData(0);
        // mic level for the HUD
        let s = 0; for (let i = 0; i < input.length; i++) s += Math.abs(input[i]);
        audioLevelRef.current = Math.min(1, (s / input.length) * 8);
        // Float32 -> Int16 PCM
        const pcm = new Int16Array(input.length);
        for (let i = 0; i < input.length; i++) {
          const x = Math.max(-1, Math.min(1, input[i]));
          pcm[i] = x < 0 ? x * 0x8000 : x * 0x7FFF;
        }
        // Int16 -> base64
        let bin = ""; const bytes = new Uint8Array(pcm.buffer);
        for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        ws.send(JSON.stringify({ audio: btoa(bin) }));
      };
      setLiveOn(true); setStatus("LIVE");
      hudStateRef.current = "listening";
    };

    ws.onmessage = (ev) => {
      let msg: any; try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.type === "audio" && msg.data) {
        // base64 -> Int16 PCM @24kHz -> play scheduled
        const bin = atob(msg.data);
        const bytes = new Uint8Array(bin.length);
        for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        const pcm = new Int16Array(bytes.buffer);
        const f32 = new Float32Array(pcm.length);
        for (let i = 0; i < pcm.length; i++) f32[i] = pcm[i] / 0x8000;
        const buf = ctxOut.createBuffer(1, f32.length, 24000);
        buf.copyToChannel(f32, 0);
        const node = ctxOut.createBufferSource();
        node.buffer = buf; node.connect(ctxOut.destination);
        const now = ctxOut.currentTime;
        if (livePlayTime.current < now) livePlayTime.current = now;
        node.start(livePlayTime.current);
        livePlayTime.current += buf.duration;
        hudStateRef.current = "speaking";
        audioLevelRef.current = 0.7;
      } else if (msg.type === "text" && msg.text) {
        setHistory(h => {
          const last = h[h.length - 1];
          if (last && last.role === "assistant" && last.content.startsWith("\u{1F3A4} ")) {
            return [...h.slice(0, -1), { role: "assistant", content: last.content + msg.text }];
          }
          return [...h, { role: "assistant", content: "\u{1F3A4} " + msg.text }];
        });
      } else if (msg.type === "turn_complete") {
        hudStateRef.current = "listening";
      } else if (msg.type === "error") {
        setHistory(h => [...h, { role: "system", content: `Live voice: ${msg.message}` }]);
        stopLive();
      }
    };
    ws.onerror = () => { setHistory(h => [...h, { role: "system", content: "Live voice connection failed." }]); stopLive(); };
    ws.onclose = () => { if (liveOn) stopLive(); };
  }, [liveOn, stopLive]);

  /* ── always-on VAD ── */
  useEffect(() => {
    if (!alwaysOn) { audioLevelRef.current = 0; return; }
    let cancelled = false, stream: MediaStream | null = null, ctx: AudioContext | null = null;
    let timer: ReturnType<typeof setInterval> | null = null, rec: MediaRecorder | null = null;
    let chunks: Blob[] = [], speaking = false, lastLoud = 0;
    const mime = getAudioMime();

    (async () => {
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, sampleRate: 16000 } }); }
      catch { setAlwaysOn(false); setHistory(h => [...h, { role: "system", content: "Microphone access denied." }]); return; }
      ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
      if (ctx.state === "suspended") await ctx.resume();
      const src = ctx.createMediaStreamSource(stream);
      const an = ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
      const buf = new Uint8Array(an.frequencyBinCount);

      timer = setInterval(() => {
        if (cancelled) return;
        an.getByteFrequencyData(buf);
        let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i];
        const v = sum / buf.length;
        audioLevelRef.current = Math.min(1, v / 90);
        const now = performance.now(), talking = v > THRESH;
        if (talking && playingRef.current) stopRef.current();
        if (!busyRef.current && talking) {
          if (!speaking) {
            speaking = true; chunks = [];
            rec = new MediaRecorder(stream!, mime ? { mimeType: mime } : undefined);
            rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
            rec.onstop = () => { const b = new Blob(chunks, { type: mime || "audio/webm" }); if (b.size > 3000) transcribeAndAsk(b); };
            rec.start();
          }
          lastLoud = now;
        } else if (speaking && now - lastLoud > SILENCE_MS) {
          speaking = false; try { if (rec && rec.state !== "inactive") rec.stop(); } catch {}
        }
      }, 100);
    })();

    return () => {
      cancelled = true; if (timer) clearInterval(timer);
      try { if (rec && rec.state !== "inactive") rec.stop(); } catch {}
      stream?.getTracks().forEach(t => t.stop()); ctx?.close().catch(() => {});
      audioLevelRef.current = 0;
    };
  }, [alwaysOn, transcribeAndAsk]);

  /* ── camera ── */
  const openCam = useCallback(async () => {
    const tryOpen = async (c: MediaStreamConstraints) => {
      const stream = await navigator.mediaDevices.getUserMedia(c);
      camStreamRef.current = stream; setCamOpen(true);
      setTimeout(() => { if (videoRef.current) { videoRef.current.srcObject = stream; videoRef.current.play().catch(() => {}); } }, 80);
    };
    try { await tryOpen({ video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 } } }); }
    catch { try { await tryOpen({ video: true }); } catch (e) { setHistory(h => [...h, { role: "system", content: `Camera denied: ${e}` }]); } }
  }, []);
  const closeCam = useCallback(() => {
    camStreamRef.current?.getTracks().forEach(t => t.stop()); camStreamRef.current = null; setCamOpen(false);
  }, []);

  /* ── file upload ── */
  const fileRef = useRef<HTMLInputElement>(null);
  const onFile = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]; e.target.value = ""; if (!file) return;
    if (file.type.startsWith("image/")) {
      const reader = new FileReader();
      reader.onload = async () => {
        const b64 = String(reader.result).split(",")[1];
        const prompt = input.trim() || "Describe this image.";
        setHistory(h => [...h, { role: "user", content: `[IMAGE] ${prompt}` }]);
        setInput(""); setBusy(true); setStatus("SCANNING");
        try {
          const res = await fetch(`${API}/vision`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ image: b64, prompt }) });
          const reply = (await res.json()).response ?? "";
          setHistory(h => [...h, { role: "assistant", content: reply }]); speak(reply);
        } catch (err) { setHistory(h => [...h, { role: "system", content: `ERROR: ${err}` }]); }
        finally { setBusy(false); setStatus("ONLINE"); }
      };
      reader.readAsDataURL(file);
    } else {
      const isCV = /cv|resume|lebenslauf/i.test(file.name);
      setBusy(true); setStatus(isCV ? "PROCESSING CV" : "READING");
      try {
        const form = new FormData(); form.append("file", file);
        const endpoint = isCV ? `${API}/profile/from_cv_file` : `${API}/ingest`;
        const res = await fetch(endpoint, { method: "POST", body: form });
        const data = await res.json();
        if (isCV) setHistory(h => [...h, { role: "system", content: "CV processed. Searching for matching jobs in the background…" }]);
        else if (data.text) { setDoc({ name: data.name, text: data.text }); setHistory(h => [...h, { role: "system", content: `Loaded "${data.name}" — ask me about it.` }]); }
        else setHistory(h => [...h, { role: "system", content: `Could not read ${file.name}.` }]);
      } catch (err) { setHistory(h => [...h, { role: "system", content: `ERROR: ${err}` }]); }
      finally { setBusy(false); setStatus("ONLINE"); }
    }
  }, [input, speak]);

  const onKey = (e: React.KeyboardEvent) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); ask(input); } };

  return (
    <>
      {!booted && (
        <div className="boot">
          <div className="boot-title">J.A.R.V.I.S</div>
          <div className="boot-sub">NVIDIA NIM EDITION</div>
          <div className="boot-lines">
            {BOOT.slice(0, bootIdx + 1).map((l, i) => <div key={i} className="boot-line">{l}</div>)}
          </div>
          <div className="boot-bar-wrap"><div className="boot-bar" style={{ width: `${((bootIdx + 1) / BOOT.length) * 100}%` }} /></div>
        </div>
      )}

      <div className={`hud${booted ? " ready" : ""}`}>
        <div className="hexbg" aria-hidden />
        <div className="scan" aria-hidden />

        <header className="topbar">
          <div className="tb-l">
            <div className="brand">J.A.R.V.I.S</div>
            <div className="brand-sub">JUST A RATHER VERY INTELLIGENT SYSTEM</div>
          </div>
          <div className="tb-r">
            <div className="clock">{time}</div>
            <div className={`status-pill${busy ? " sp-busy" : alwaysOn ? " sp-live" : ""}`}><div className="sdot" />{status}</div>
          </div>
        </header>

        {/* reactive canvas core */}
        <div className="core-wrap">
          <canvas ref={canvasRef} className="core-canvas" />
        </div>

        {camOpen && (
          <div className="cam-wrap">
            <div className="cam-corners"><span /><span /><span /><span /></div>
            <video ref={videoRef} autoPlay playsInline muted className="cam-vid" />
            <div className="cam-bar"><span className="cam-label">◉ LIVE</span><button className="cam-close" onClick={closeCam}>CLOSE ✕</button></div>
          </div>
        )}

        <main className="chat">
          {history.length === 0 && (
            <div className="empty">
              <div className="e-title">AWAITING COMMAND</div>
              <div className="e-sub">Type · hold mic · enable always-listen · say "Jarvis …" · show camera · drop a file or CV</div>
            </div>
          )}
          {history.map((m, i) => (
            <div key={i} className={`msg msg-${m.role}`}>
              <span className="who">{m.role === "user" ? "YOU" : m.role === "assistant" ? "JARVIS" : "SYS"}</span>
              <div className="bubble">{m.role === "assistant" && <div className="bglow" />}<span className="txt">{m.content}</span></div>
            </div>
          ))}
          {busy && <div className="msg msg-assistant"><span className="who">JARVIS</span><div className="bubble"><div className="bglow" /><span className="dots"><span /><span /><span /></span></div></div>}
          <div ref={bottomRef} />
        </main>

        {doc && <div className="docchip">◈ {doc.name}<button onClick={() => setDoc(null)}>✕</button></div>}

        <footer className="bar">
          <input ref={fileRef} type="file" hidden onChange={onFile} accept="image/*,.pdf,.docx,.txt,.md,.csv" />
          <div className="bar-btns">
            <button className="btn" onClick={() => fileRef.current?.click()} title="Upload file or CV">⊕</button>
            <button
              className={`btn${recording ? " b-rec" : ""}`}
              onMouseDown={startPTT} onMouseUp={stopPTT} onMouseLeave={stopPTT}
              onTouchStart={(e) => { e.preventDefault(); startPTT(); }}
              onTouchEnd={(e) => { e.preventDefault(); stopPTT(); }}
              disabled={liveOn}
              title="Hold to talk (press and hold, release to send)">{recording ? "●" : "◉"}</button>
            {liveAvail && (
              <button
                className={`btn${liveOn ? " b-live" : ""}`}
                onClick={startLive}
                title="Real-time voice (Gemini Live)">⚡</button>
            )}
            <button className={`btn${alwaysOn ? " b-live" : ""}`} onClick={() => setAlwaysOn(v => !v)} title="Always listening">{alwaysOn ? "☊" : "⊘"}</button>
            <button className={`btn${wakeOn ? " b-live" : ""}`} onClick={() => setWakeOn(v => !v)} title='Wake word'>{wakeOn ? "✦" : "✧"}</button>
            <button className={`btn${camOpen ? " b-live" : ""}`} onClick={() => camOpen ? closeCam() : openCam()} title="Camera">◫</button>
            <button className={`btn${speakOn ? " b-on" : ""}`} onClick={() => setSpeakOn(s => !s)} title="Voice reply">{speakOn ? "▶" : "▷"}</button>
          </div>
          <input className="field" value={input} onChange={e => setInput(e.target.value)} onKeyDown={onKey}
            placeholder={recording ? "LISTENING…" : alwaysOn ? (wakeOn ? 'Say "Jarvis …"' : "Listening…") : "Type a command…"} disabled={busy} />
          <button className="send" onClick={() => ask(input)} disabled={busy || !input.trim()}>SEND</button>
        </footer>

        <nav className="nav">
          <a href="/" className="na na-active">HUD</a>
          <a href="/jobs" className="na">CAREERS</a>
          <a href="/applications" className="na">APPS</a>
          <a href="/briefing" className="na">BRIEFING</a>
          <a href="/goals" className="na">GOALS</a>
          <a href="/setup" className="na">SETUP</a>
        </nav>
      </div>

      <style jsx global>{`
        @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;700;900&family=IBM+Plex+Mono:wght@400;500&display=swap');
        *,*::before,*::after{box-sizing:border-box;margin:0;padding:0;}
        html,body{height:100%;overflow:hidden;background:#00060a;}
        body{color:#8ffcff;font-family:'IBM Plex Mono',monospace;}
        ::-webkit-scrollbar{width:3px;}::-webkit-scrollbar-thumb{background:#0d3347;}
        a{text-decoration:none;}

        .boot{position:fixed;inset:0;z-index:200;background:#00060a;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px;animation:bFade .5s ease 1.7s forwards;}
        .boot-title{font-family:'Orbitron',sans-serif;font-weight:900;font-size:clamp(22px,5vw,44px);letter-spacing:12px;color:#00d4ff;text-shadow:0 0 30px rgba(0,212,255,.8);}
        .boot-sub{font-size:10px;letter-spacing:4px;color:#2a7a8a;}
        .boot-lines{display:flex;flex-direction:column;gap:5px;min-height:130px;width:min(340px,90vw);}
        .boot-line{font-size:11px;color:#4aa8b8;letter-spacing:1px;animation:bLine .25s ease;}
        .boot-bar-wrap{width:min(340px,90vw);height:2px;background:#061620;}
        .boot-bar{height:100%;background:linear-gradient(90deg,#004466,#00d4ff);box-shadow:0 0 8px #00d4ff;transition:width .3s ease;}
        @keyframes bFade{to{opacity:0;pointer-events:none;}}
        @keyframes bLine{from{opacity:0;transform:translateX(-6px);}to{opacity:1;transform:none;}}

        .hud{height:100vh;display:flex;flex-direction:column;position:relative;overflow:hidden;opacity:0;transition:opacity .7s ease;}
        .hud.ready{opacity:1;}
        .hexbg{position:fixed;inset:0;pointer-events:none;opacity:.4;background-image:linear-gradient(30deg,rgba(0,200,255,.04) 12%,transparent 12.5%,transparent 87%,rgba(0,200,255,.04) 87.5%),linear-gradient(150deg,rgba(0,200,255,.04) 12%,transparent 12.5%,transparent 87%,rgba(0,200,255,.04) 87.5%);background-size:46px 80px;}
        .scan{position:fixed;left:0;right:0;height:90px;pointer-events:none;background:linear-gradient(180deg,transparent,rgba(0,200,255,.02) 50%,transparent);animation:scan 11s linear infinite;}
        @keyframes scan{0%{top:-90px;}100%{top:100vh;}}

        .topbar{position:relative;z-index:10;display:flex;align-items:center;justify-content:space-between;padding:8px 14px;border-bottom:1px solid rgba(0,200,255,.12);background:rgba(0,6,10,.95);flex-shrink:0;}
        .brand{font-family:'Orbitron',sans-serif;font-weight:700;font-size:14px;letter-spacing:6px;color:#00d4ff;text-shadow:0 0 10px rgba(0,200,255,.5);}
        .brand-sub{font-size:7px;letter-spacing:1.5px;color:#1a5a6a;margin-top:1px;}
        .tb-r{display:flex;align-items:center;gap:10px;}
        .clock{font-family:'Orbitron',sans-serif;font-size:12px;letter-spacing:2px;color:#3a9aaa;}
        .status-pill{display:flex;align-items:center;gap:5px;font-size:9px;letter-spacing:2px;color:#3a8a9a;padding:3px 8px;border:1px solid rgba(0,200,255,.15);border-radius:3px;background:rgba(0,20,30,.6);}
        .sdot{width:5px;height:5px;border-radius:50%;background:#00ff88;box-shadow:0 0 6px #00ff88;animation:dp 2s ease-in-out infinite;}
        .sp-busy .sdot{background:#00d4ff;animation:dp .5s ease-in-out infinite;}
        @keyframes dp{0%,100%{opacity:1;}50%{opacity:.3;}}

        .core-wrap{position:relative;flex:1;min-height:0;display:flex;align-items:center;justify-content:center;}
        .core-canvas{width:100%;height:100%;display:block;}

        .cam-wrap{position:absolute;top:60px;right:14px;z-index:30;width:min(34vw,300px);border:1px solid rgba(0,255,136,.25);border-radius:6px;overflow:hidden;box-shadow:0 0 24px rgba(0,255,136,.12);}
        .cam-vid{width:100%;display:block;}
        .cam-bar{position:absolute;bottom:0;left:0;right:0;display:flex;justify-content:space-between;align-items:center;padding:4px 8px;background:rgba(0,8,14,.7);}
        .cam-label{font-size:9px;letter-spacing:2px;color:#40e8a0;}
        .cam-close{background:none;border:1px solid rgba(255,100,100,.3);color:#ff8888;font-size:9px;letter-spacing:1px;cursor:pointer;padding:2px 6px;border-radius:3px;}
        .cam-corners{position:absolute;inset:0;pointer-events:none;z-index:1;}
        .cam-corners span{position:absolute;width:12px;height:12px;border-color:rgba(0,255,136,.6);border-style:solid;}
        .cam-corners span:nth-child(1){top:0;left:0;border-width:2px 0 0 2px;}
        .cam-corners span:nth-child(2){top:0;right:0;border-width:2px 2px 0 0;}
        .cam-corners span:nth-child(3){bottom:28px;left:0;border-width:0 0 2px 2px;}
        .cam-corners span:nth-child(4){bottom:28px;right:0;border-width:0 2px 2px 0;}

        .chat{position:absolute;left:0;right:0;bottom:96px;max-height:38vh;overflow-y:auto;padding:0 clamp(10px,4vw,60px);display:flex;flex-direction:column;gap:10px;z-index:8;pointer-events:none;}
        .chat .msg, .chat .empty{pointer-events:auto;}
        .empty{margin:auto;text-align:center;display:flex;flex-direction:column;gap:8px;background:rgba(0,6,10,.6);padding:14px;border-radius:8px;}
        .e-title{font-family:'Orbitron',sans-serif;font-size:12px;letter-spacing:3px;color:#1a6a7a;}
        .e-sub{font-size:11px;color:#2a5a64;max-width:320px;line-height:1.6;}
        .msg{display:flex;gap:9px;align-items:flex-start;animation:mIn .25s ease;}
        @keyframes mIn{from{opacity:0;transform:translateY(8px);}to{opacity:1;transform:none;}}
        .who{flex:0 0 44px;font-size:8px;letter-spacing:2px;padding-top:6px;font-family:'Orbitron',sans-serif;}
        .msg-user{flex-direction:row-reverse;}
        .msg-user .who{text-align:right;color:#2a5a6a;}
        .msg-assistant .who{color:#00b8d9;}
        .msg-system .who{color:#ff6644;}
        .bubble{position:relative;max-width:80%;}
        .bglow{position:absolute;inset:0;border-radius:6px;box-shadow:0 0 16px rgba(0,200,255,.08);pointer-events:none;}
        .txt{display:block;font-size:13.5px;line-height:1.55;padding:9px 13px;border-radius:6px;white-space:pre-wrap;word-break:break-word;backdrop-filter:blur(4px);}
        .msg-user .txt{background:rgba(0,28,42,.88);border:1px solid rgba(0,200,255,.1);color:#9ad8ea;}
        .msg-assistant .txt{background:rgba(0,12,24,.92);border:1px solid rgba(0,200,255,.18);color:#c8eef8;}
        .msg-system .txt{background:rgba(20,6,4,.9);border:1px solid rgba(255,100,60,.2);color:#ffb080;font-size:11px;}
        .dots{display:flex;gap:5px;padding:12px;}
        .dots span{width:6px;height:6px;border-radius:50%;background:#00d4ff;box-shadow:0 0 6px #00d4ff;animation:db 1.2s ease-in-out infinite;}
        .dots span:nth-child(2){animation-delay:.2s;}.dots span:nth-child(3){animation-delay:.4s;}
        @keyframes db{0%,100%{transform:translateY(0);opacity:.4;}50%{transform:translateY(-5px);opacity:1;}}

        .docchip{position:absolute;left:clamp(10px,4vw,60px);bottom:140px;z-index:9;display:inline-flex;align-items:center;gap:8px;font-size:10px;letter-spacing:1px;color:#00c8e0;background:rgba(0,18,30,.9);border:1px solid rgba(0,200,255,.2);padding:4px 10px;border-radius:3px;}
        .docchip button{background:none;border:none;color:#3a7a8a;cursor:pointer;font-size:11px;}

        .bar{position:relative;z-index:10;display:flex;align-items:center;gap:6px;padding:8px clamp(8px,3vw,40px);border-top:1px solid rgba(0,200,255,.12);background:rgba(0,4,10,.97);flex-shrink:0;}
        .bar-btns{display:flex;gap:4px;flex-shrink:0;}
        .btn{width:38px;height:38px;border-radius:5px;background:transparent;cursor:pointer;border:1px solid rgba(0,200,255,.15);color:#4a9aaa;font-size:14px;transition:all .15s;display:flex;align-items:center;justify-content:center;}
        .btn:hover{border-color:rgba(0,200,255,.4);color:#00d4ff;box-shadow:0 0 8px rgba(0,200,255,.15);}
        .b-on{border-color:rgba(0,200,255,.3);color:#00ccee;}
        .b-live{border-color:rgba(0,255,136,.45);color:#40e8a0;box-shadow:0 0 8px rgba(0,255,136,.2);}
        .b-rec{border-color:rgba(255,60,80,.45);color:#ff6070;animation:rblink .7s ease-in-out infinite;}
        @keyframes rblink{0%,100%{box-shadow:0 0 6px rgba(255,60,80,.2);}50%{box-shadow:0 0 14px rgba(255,60,80,.5);}}
        .field{flex:1;height:38px;background:rgba(0,10,20,.8);border:1px solid rgba(0,200,255,.15);border-radius:5px;color:#c0e8f8;font-family:inherit;font-size:13px;padding:0 11px;outline:none;}
        .field:focus{border-color:rgba(0,200,255,.35);}
        .field::placeholder{color:#1a5a6a;}.field:disabled{opacity:.5;}
        .send{height:38px;padding:0 14px;border-radius:5px;cursor:pointer;background:transparent;border:1px solid rgba(0,200,255,.3);color:#00ccee;font-family:'Orbitron',sans-serif;letter-spacing:2px;font-size:11px;transition:all .15s;}
        .send:hover:not(:disabled){background:rgba(0,200,255,.08);box-shadow:0 0 10px rgba(0,200,255,.2);}
        .send:disabled{opacity:.25;cursor:not-allowed;}

        .nav{display:flex;justify-content:center;gap:2px;padding:4px 10px;background:rgba(0,3,8,.95);border-top:1px solid rgba(0,200,255,.06);flex-shrink:0;}
        .na{font-family:'Orbitron',sans-serif;font-size:7.5px;letter-spacing:2px;color:#1a5a6a;padding:4px 10px;border-radius:3px;transition:all .15s;border:1px solid transparent;}
        .na:hover{color:#00ccee;border-color:rgba(0,200,255,.15);}
        .na-active{color:#00b8d4;border-color:rgba(0,200,255,.2);background:rgba(0,200,255,.05);}
      `}</style>
    </>
  );
}
