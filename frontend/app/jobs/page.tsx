"use client";

import { useState, useEffect, useCallback } from "react";

const API = "http://localhost:8000";

interface Job {
  id: number;
  company: string;
  title: string;
  location: string;
  url: string;
  score: number;
  matched_skills: string[];
  missing_skills: string[];
  status: string;
}

const TABS = ["all", "new", "saved", "applied", "dismissed"] as const;
type Tab = (typeof TABS)[number];

export default function Jobs() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [tab, setTab] = useState<Tab>("all");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");

  const load = useCallback(async (t: Tab) => {
    setBusy(true);
    try {
      const q = t === "all" ? "" : `?status=${t}`;
      const r = await fetch(`${API}/jobs${q}`);
      const d = await r.json();
      setJobs(d.jobs || []);
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { load(tab); }, [tab, load]);

  const searchNow = useCallback(async () => {
    setBusy(true); setNote("Searching official sources and scoring against your CV…");
    try {
      const r = await fetch(`${API}/jobs/search`, { method: "POST" });
      const d = await r.json();
      const top = d.top ? ` Top: ${d.top.company || d.top.title} (${d.top.score}%).` : "";
      setNote(`Found ${d.new} new of ${d.fetched} fetched.${top}`);
      await load(tab);
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, [tab, load]);

  const setStatus = useCallback(async (id: number, status: string) => {
    setJobs((prev) => prev.filter((j) => tab === "all" || j.id !== id));
    await fetch(`${API}/jobs/${id}`, {
      method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    }).catch(() => {});
    if (tab === "all") load(tab);
  }, [tab, load]);

  const scoreColor = (s: number) => (s >= 75 ? "#18d08a" : s >= 50 ? "#e0c020" : "#8a6a3a");

  return (
    <div className="wrap">
      <div className="head">
        <h1>Career OS</h1>
        <button className="go" onClick={searchNow} disabled={busy}>{busy ? "…" : "Search now"}</button>
        <a className="go alt" href="/">← Jarvis</a>
      </div>

      <div className="tabs">
        {TABS.map((t) => (
          <button key={t} className={`tab ${tab === t ? "on" : ""}`} onClick={() => setTab(t)}>{t}</button>
        ))}
      </div>

      {note && <p className="note">{note}</p>}

      {jobs.length === 0 && !busy && <p className="empty">No jobs here yet. Press Search now.</p>}

      <div className="list">
        {jobs.map((j) => (
          <div key={j.id} className="job">
            <div className="bar" style={{ background: scoreColor(j.score) }} />
            <div className="body">
              <div className="row1">
                <span className="score" style={{ color: scoreColor(j.score) }}>{j.score}%</span>
                <span className="title">{j.title || "(untitled)"}</span>
              </div>
              <div className="meta">{j.company}{j.location ? ` · ${j.location}` : ""} · {j.status}</div>
              {j.matched_skills?.length > 0 && (
                <div className="chips">{j.matched_skills.map((s) => <span key={s} className="chip ok">{s}</span>)}</div>
              )}
              {j.missing_skills?.length > 0 && (
                <div className="chips">gap: {j.missing_skills.map((s) => <span key={s} className="chip gap">{s}</span>)}</div>
              )}
              <div className="actions">
                {j.url && <a className="act" href={j.url} target="_blank" rel="noreferrer">Open</a>}
                <button className="act" onClick={() => setStatus(j.id, "saved")}>Save</button>
                <button className="act" onClick={() => setStatus(j.id, "applied")}>Applied</button>
                <button className="act dim" onClick={() => setStatus(j.id, "dismissed")}>Dismiss</button>
              </div>
            </div>
          </div>
        ))}
      </div>

      <style jsx global>{`
        * { box-sizing: border-box; }
        body { margin: 0; background: #03070d; color: #cdeaf2; font-family: 'IBM Plex Mono', ui-monospace, monospace; }
        .wrap { max-width: 820px; margin: 0 auto; padding: 30px 18px; }
        .head { display: flex; align-items: center; gap: 12px; }
        h1 { font-size: 22px; letter-spacing: 4px; color: #8fe6ff; margin: 0; flex: 1; }
        .go { padding: 9px 14px; border: 1px solid #1f7c98; color: #6fe9ff; background: transparent; border-radius: 6px; cursor: pointer; font: inherit; letter-spacing: 1px; text-decoration: none; }
        .go:hover:not(:disabled) { background: #07212c; } .go:disabled { opacity: .4; }
        .go.alt { border-color: #123141; color: #3f7c8c; }
        .tabs { display: flex; gap: 6px; margin: 16px 0; flex-wrap: wrap; }
        .tab { padding: 6px 12px; border: 1px solid #123141; background: #060f16; color: #6fd6f2; border-radius: 6px; cursor: pointer; font: inherit; font-size: 12px; text-transform: uppercase; letter-spacing: 1px; }
        .tab.on { border-color: #2fd0ff; color: #aef; }
        .note { color: #8fe6ff; font-size: 13px; }
        .empty { color: #2c5563; margin-top: 30px; text-align: center; }
        .list { display: flex; flex-direction: column; gap: 10px; margin-top: 10px; }
        .job { display: flex; border: 1px solid #0e2f3c; background: #06131c; border-radius: 8px; overflow: hidden; }
        .bar { width: 4px; flex: 0 0 4px; }
        .body { padding: 12px 14px; flex: 1; }
        .row1 { display: flex; align-items: baseline; gap: 10px; }
        .score { font-weight: 700; font-size: 16px; }
        .title { font-size: 14px; color: #dff; }
        .meta { font-size: 12px; color: #3f7c8c; margin: 3px 0 8px; }
        .chips { display: flex; flex-wrap: wrap; gap: 5px; margin: 4px 0; font-size: 11px; color: #3f7c8c; align-items: center; }
        .chip { padding: 2px 7px; border-radius: 10px; font-size: 11px; }
        .chip.ok { background: rgba(40,230,150,0.12); color: #6ff0bf; border: 1px solid #185; }
        .chip.gap { background: rgba(224,192,32,0.10); color: #e0c878; border: 1px solid #553; }
        .actions { display: flex; gap: 8px; margin-top: 10px; }
        .act { padding: 5px 12px; border: 1px solid #1f6c84; background: transparent; color: #6fe9ff; border-radius: 5px; cursor: pointer; font: inherit; font-size: 12px; text-decoration: none; }
        .act:hover { background: #07212c; } .act.dim { border-color: #4a2a2a; color: #d98; }
      `}</style>
    </div>
  );
}
