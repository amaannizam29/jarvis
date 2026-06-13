"use client";

import { useState, useEffect, useCallback } from "react";

const API = "http://localhost:8000";

interface Status {
  google: boolean;
  cv: boolean;
  telegram: boolean;
  telegram_detail: string;
  profile: boolean;
  complete: boolean;
}

export default function Setup() {
  const [step, setStep] = useState(1);
  const [status, setStatus] = useState<Status | null>(null);
  const [msg, setMsg] = useState("");
  const [loc, setLoc] = useState("");
  const [uni, setUni] = useState("");
  const [interests, setInterests] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const r = await fetch(`${API}/onboarding/status`);
      setStatus(await r.json());
    } catch { /* backend down */ }
  }, []);

  useEffect(() => {
    refresh();
    const p = new URLSearchParams(window.location.search);
    if (p.get("google") === "ok") { setMsg("Google connected."); setStep(2); }
    if (p.get("google") === "error") setMsg("Google connection failed. Check client_secret.json and the redirect URI.");
  }, [refresh]);

  const connectGoogle = () => { window.location.href = `${API}/auth/google/login`; };

  const uploadCV = useCallback(async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setBusy(true); setMsg("Reading CV…");
    try {
      const form = new FormData(); form.append("file", file);
      const r = await fetch(`${API}/profile/from_cv_file`, { method: "POST", body: form });
      const d = await r.json();
      setMsg(r.ok ? `CV parsed (${d.chars} chars).` : `Error: ${d.detail || "failed"}`);
      await refresh();
    } catch (err) { setMsg(`Error: ${err}`); }
    finally { setBusy(false); }
  }, [refresh]);

  const saveProfile = useCallback(async () => {
    setBusy(true);
    try {
      await fetch(`${API}/onboarding/profile`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ location: loc, university: uni, interests }),
      });
      await fetch(`${API}/onboarding/complete`, { method: "POST" });
      setMsg("Setup complete.");
      await refresh();
    } catch (err) { setMsg(`Error: ${err}`); }
    finally { setBusy(false); }
  }, [loc, uni, interests, refresh]);

  const dot = (ok: boolean) => (ok ? "●" : "○");

  return (
    <div className="wrap">
      <h1>JarvisOS Setup</h1>
      <div className="steps">
        {[1, 2, 3, 4].map((n) => (
          <button key={n} className={`stp ${step === n ? "on" : ""}`} onClick={() => setStep(n)}>
            {n}. {["Google", "CV", "Telegram", "Profile"][n - 1]}
          </button>
        ))}
      </div>

      {status && (
        <div className="state">
          {dot(status.google)} Google &nbsp; {dot(status.cv)} CV &nbsp; {dot(status.telegram)} Telegram &nbsp;
          {dot(status.profile)} Profile &nbsp; {status.complete ? "· READY" : ""}
        </div>
      )}

      <div className="card">
        {step === 1 && (
          <>
            <h2>Step 1 · Connect Google</h2>
            <p>Authorize Gmail, Calendar, and Drive. You will be sent to Google and back.</p>
            <p className="hint">Requires a Google Cloud OAuth client (client_secret.json) in the project,
              with redirect URI <code>{API}/auth/google/callback</code> registered.</p>
            {status?.google
              ? <p className="ok">Connected.</p>
              : <button className="go" onClick={connectGoogle}>Connect Google</button>}
          </>
        )}

        {step === 2 && (
          <>
            <h2>Step 2 · Upload CV</h2>
            <p>Your CV is parsed into a structured profile (skills, education, projects).</p>
            <label className="go">
              Choose file
              <input type="file" hidden accept=".pdf,.docx,.txt" onChange={uploadCV} disabled={busy} />
            </label>
            {status?.cv && <p className="ok">CV on file.</p>}
          </>
        )}

        {step === 3 && (
          <>
            <h2>Step 3 · Connect Telegram</h2>
            <p>Message your bot {status?.telegram_detail ? <b>{status.telegram_detail}</b> : ""} and send <code>/status</code>.</p>
            <p className="hint">The bot token and your chat ID live in the .env file. Once set, this verifies automatically.</p>
            <button className="go" onClick={refresh}>Verify</button>
            {status?.telegram ? <p className="ok">Telegram reachable.</p> : <p className="warn">Not reachable yet.</p>}
          </>
        )}

        {step === 4 && (
          <>
            <h2>Step 4 · Complete profile</h2>
            <input className="f" placeholder="Location (e.g. Schweinfurt)" value={loc} onChange={(e) => setLoc(e.target.value)} />
            <input className="f" placeholder="University (e.g. THWS)" value={uni} onChange={(e) => setUni(e.target.value)} />
            <input className="f" placeholder="Career interests (e.g. robotics, embedded, UAV)" value={interests} onChange={(e) => setInterests(e.target.value)} />
            <button className="go" onClick={saveProfile} disabled={busy}>Finish</button>
          </>
        )}

        {msg && <p className="msg">{msg}</p>}
      </div>

      <a className="back" href="/">← Back to Jarvis</a>

      <style jsx global>{`
        * { box-sizing: border-box; }
        body { margin: 0; background: #03070d; color: #cdeaf2; font-family: 'IBM Plex Mono', ui-monospace, monospace; }
        .wrap { max-width: 640px; margin: 0 auto; padding: 40px 20px; }
        h1 { font-size: 22px; letter-spacing: 4px; color: #8fe6ff; }
        h2 { font-size: 16px; color: #6fe9ff; margin-bottom: 8px; }
        p { line-height: 1.55; font-size: 14px; }
        .steps { display: flex; gap: 6px; flex-wrap: wrap; margin: 16px 0; }
        .stp { flex: 1; min-width: 120px; padding: 8px; border: 1px solid #123141; background: #060f16; color: #6fd6f2; border-radius: 6px; cursor: pointer; font: inherit; font-size: 12px; }
        .stp.on { border-color: #2fd0ff; box-shadow: 0 0 10px rgba(0,200,255,0.2); }
        .state { font-size: 12px; color: #3f7c8c; margin-bottom: 12px; }
        .card { border: 1px solid #0e2f3c; background: #06131c; border-radius: 8px; padding: 20px; min-height: 200px; }
        .hint { color: #3f7c8c; font-size: 12px; }
        .ok { color: #6ff0bf; } .warn { color: #ffce8a; } .msg { color: #8fe6ff; margin-top: 14px; }
        code { color: #9fe; background: #07212c; padding: 1px 5px; border-radius: 4px; }
        .go { display: inline-block; margin-top: 14px; padding: 10px 18px; border: 1px solid #1f7c98; color: #6fe9ff; background: transparent; border-radius: 6px; cursor: pointer; font: inherit; letter-spacing: 1px; }
        .go:hover { background: #07212c; }
        .f { display: block; width: 100%; margin: 8px 0; height: 42px; padding: 0 12px; background: #060f16; border: 1px solid #123141; border-radius: 6px; color: #d7f2fa; font: inherit; }
        .back { display: inline-block; margin-top: 22px; color: #3f7c8c; text-decoration: none; }
      `}</style>
    </div>
  );
}
