"use client";

import { useState, useEffect, useCallback } from "react";

const API = "http://localhost:8000";
const STATUSES = ["applied", "interview", "rejected", "offer"];

interface App {
  id: number;
  company: string;
  role: string;
  status: string;
  ats_score: number;
  ats_missing: string[];
  created_at: string;
}

export default function Applications() {
  const [apps, setApps] = useState<App[]>([]);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const r = await fetch(`${API}/applications`);
      setApps((await r.json()).applications || []);
    } catch { /* backend down */ }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const setStatus = useCallback(async (id: number, status: string) => {
    setApps((prev) => prev.map((a) => (a.id === id ? { ...a, status } : a)));
    await fetch(`${API}/applications/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    }).catch(() => load());
  }, [load]);

  const color = (s: string) =>
    s === "offer" ? "#18d08a" : s === "interview" ? "#2fd0ff" : s === "rejected" ? "#d98" : "#8fd";

  const counts = STATUSES.map((s) => `${s}: ${apps.filter((a) => a.status === s).length}`).join("  ·  ");

  return (
    <div className="wrap">
      <div className="head">
        <h1>Applications</h1>
        <button className="go" onClick={load} disabled={busy}>Refresh</button>
        <a className="go alt" href="/jobs">Jobs →</a>
        <a className="go alt" href="/">← Jarvis</a>
      </div>
      <p className="counts">{apps.length ? counts : ""}</p>

      {apps.length === 0 && !busy && (
        <p className="empty">No applications yet. From the Jobs page or Telegram, say
          &ldquo;apply to Bosch internship #1&rdquo;.</p>
      )}

      <div className="list">
        {apps.map((a) => (
          <div key={a.id} className="app">
            <div className="bar" style={{ background: color(a.status) }} />
            <div className="body">
              <div className="row1">
                <span className="ats" title="ATS keyword coverage">ATS {a.ats_score}%</span>
                <span className="role">{a.role || "(role)"}</span>
              </div>
              <div className="meta">{a.company} · #{a.id} · {a.created_at?.slice(0, 10)}</div>
              {a.ats_missing?.length > 0 && (
                <div className="chips">missing: {a.ats_missing.map((s) => <span key={s} className="chip">{s}</span>)}</div>
              )}
              <div className="actions">
                <select value={a.status} onChange={(e) => setStatus(a.id, e.target.value)} className="sel">
                  {STATUSES.map((s) => <option key={s} value={s}>{s}</option>)}
                </select>
                <a className="act" href={`${API}/applications/${a.id}/cv`} target="_blank" rel="noreferrer">CV PDF</a>
                <a className="act" href={`${API}/applications/${a.id}/cover`} target="_blank" rel="noreferrer">Cover PDF</a>
              </div>
            </div>
          </div>
        ))}
      </div>

      <style jsx global>{`
        * { box-sizing: border-box; }
        body { margin: 0; background: #03070d; color: #cdeaf2; font-family: 'IBM Plex Mono', ui-monospace, monospace; }
        .wrap { max-width: 820px; margin: 0 auto; padding: 30px 18px; }
        .head { display: flex; align-items: center; gap: 10px; }
        h1 { font-size: 22px; letter-spacing: 4px; color: #8fe6ff; margin: 0; flex: 1; }
        .go { padding: 9px 14px; border: 1px solid #1f7c98; color: #6fe9ff; background: transparent; border-radius: 6px; cursor: pointer; font: inherit; letter-spacing: 1px; text-decoration: none; }
        .go:hover:not(:disabled) { background: #07212c; } .go.alt { border-color: #123141; color: #3f7c8c; }
        .counts { color: #3f7c8c; font-size: 12px; }
        .empty { color: #2c5563; margin-top: 30px; text-align: center; }
        .list { display: flex; flex-direction: column; gap: 10px; }
        .app { display: flex; border: 1px solid #0e2f3c; background: #06131c; border-radius: 8px; overflow: hidden; }
        .bar { width: 4px; flex: 0 0 4px; }
        .body { padding: 12px 14px; flex: 1; }
        .row1 { display: flex; align-items: baseline; gap: 10px; }
        .ats { font-weight: 700; color: #6fe9ff; font-size: 13px; }
        .role { font-size: 14px; color: #dff; }
        .meta { font-size: 12px; color: #3f7c8c; margin: 3px 0 8px; }
        .chips { display: flex; flex-wrap: wrap; gap: 5px; font-size: 11px; color: #3f7c8c; align-items: center; margin-bottom: 6px; }
        .chip { padding: 2px 7px; border-radius: 10px; background: rgba(224,192,32,0.10); color: #e0c878; border: 1px solid #553; }
        .actions { display: flex; gap: 8px; align-items: center; }
        .sel { background: #060f16; color: #d7f2fa; border: 1px solid #1f6c84; border-radius: 5px; padding: 5px 8px; font: inherit; font-size: 12px; }
        .act { padding: 5px 12px; border: 1px solid #1f6c84; background: transparent; color: #6fe9ff; border-radius: 5px; cursor: pointer; font: inherit; font-size: 12px; text-decoration: none; }
        .act:hover { background: #07212c; }
      `}</style>
    </div>
  );
}
