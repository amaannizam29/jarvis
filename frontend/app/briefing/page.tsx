"use client";

import { useState, useCallback } from "react";

const API = "http://localhost:8000";

export default function Briefing() {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  const generate = useCallback(async () => {
    setBusy(true); setNote("Composing…");
    try {
      const r = await fetch(`${API}/briefing`);
      const d = await r.json();
      setText(d.briefing || "(empty)");
      setNote("");
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, []);

  const send = useCallback(async () => {
    setBusy(true); setNote("Sending to Telegram…");
    try {
      const r = await fetch(`${API}/briefing/send`, { method: "POST" });
      setNote(r.ok ? "Sent." : "Send failed.");
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, []);

  return (
    <div className="wrap">
      <h1>Daily Briefing</h1>
      <div className="row">
        <button className="go" onClick={generate} disabled={busy}>Generate</button>
        <button className="go" onClick={send} disabled={busy || !text}>Send to Telegram</button>
        <a className="go alt" href="/">← Jarvis</a>
      </div>
      {note && <p className="note">{note}</p>}
      <pre className="out">{text || "Press Generate to build today's briefing from weather, calendar, email, internships, tasks, and deadlines."}</pre>
      <style jsx global>{`
        * { box-sizing: border-box; }
        body { margin: 0; background: #03070d; color: #cdeaf2; font-family: 'IBM Plex Mono', ui-monospace, monospace; }
        .wrap { max-width: 720px; margin: 0 auto; padding: 40px 20px; }
        h1 { font-size: 22px; letter-spacing: 4px; color: #8fe6ff; }
        .row { display: flex; gap: 8px; margin: 16px 0; flex-wrap: wrap; }
        .go { padding: 10px 16px; border: 1px solid #1f7c98; color: #6fe9ff; background: transparent; border-radius: 6px; cursor: pointer; font: inherit; letter-spacing: 1px; text-decoration: none; }
        .go:hover:not(:disabled) { background: #07212c; } .go:disabled { opacity: .4; }
        .go.alt { border-color: #123141; color: #3f7c8c; }
        .note { color: #8fe6ff; font-size: 13px; }
        .out { white-space: pre-wrap; line-height: 1.6; font-size: 14px; border: 1px solid #0e2f3c; background: #06131c; border-radius: 8px; padding: 18px; color: #cdeaf2; }
      `}</style>
    </div>
  );
}
