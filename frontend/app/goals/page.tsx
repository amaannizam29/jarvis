"use client";

import { useState, useEffect, useCallback } from "react";

const API = "http://localhost:8000";

interface Goal {
  id: number;
  kind: "objective" | "key_result" | "action";
  title: string;
  parent_id: number | null;
  progress: number;
  status: string;
  due: string | null;
}

export default function Goals() {
  const [goals, setGoals] = useState<Goal[]>([]);
  const [score, setScore] = useState(0);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [newTitle, setNewTitle] = useState("");
  const [newKind, setNewKind] = useState<"objective" | "key_result" | "action">("objective");
  const [newParent, setNewParent] = useState<number | "">("");

  const load = useCallback(async () => {
    setBusy(true);
    try {
      const r = await fetch(`${API}/goals`);
      const d = await r.json();
      setGoals(d.goals || []);
      setScore(d.score || 0);
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, []);

  useEffect(() => { load(); }, [load]);

  const add = useCallback(async () => {
    if (!newTitle.trim()) return;
    setBusy(true);
    try {
      await fetch(`${API}/goals`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: newKind, title: newTitle.trim(),
          parent_id: newParent === "" ? null : Number(newParent),
        }),
      });
      setNewTitle(""); setNewParent("");
      await load();
    } catch (e) { setNote(`Error: ${e}`); }
    finally { setBusy(false); }
  }, [newTitle, newKind, newParent, load]);

  const setProgress = useCallback(async (id: number, p: number) => {
    try {
      await fetch(`${API}/goals/${id}/progress`, {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ progress: p }),
      });
      await load();
    } catch (e) { setNote(`Error: ${e}`); }
  }, [load]);

  const drop = useCallback(async (id: number) => {
    try { await fetch(`${API}/goals/${id}`, { method: "DELETE" }); await load(); }
    catch (e) { setNote(`Error: ${e}`); }
  }, [load]);

  const objectives = goals.filter(g => g.kind === "objective");
  const krs = goals.filter(g => g.kind === "key_result");
  const actions = goals.filter(g => g.kind === "action");

  const Bar = ({ p }: { p: number }) => (
    <div className="bar"><div className="fill" style={{ width: `${Math.round(p * 100)}%` }} /><span>{Math.round(p * 100)}%</span></div>
  );

  return (
    <div className="wrap">
      <header className="top">
        <div>
          <div className="title">GOALS · OKRs</div>
          <div className="sub">Overall score {Math.round(score * 100)}%</div>
        </div>
        <nav className="nav">
          <a href="/">HUD</a><a href="/jobs">CAREERS</a><a href="/applications">APPS</a>
          <a href="/briefing">BRIEFING</a><a href="/goals" className="active">GOALS</a><a href="/setup">SETUP</a>
        </nav>
      </header>

      <div className="add">
        <select value={newKind} onChange={e => setNewKind(e.target.value as any)}>
          <option value="objective">Objective</option>
          <option value="key_result">Key Result</option>
          <option value="action">Action</option>
        </select>
        {newKind !== "objective" && (
          <select value={newParent} onChange={e => setNewParent(e.target.value === "" ? "" : Number(e.target.value))}>
            <option value="">— parent —</option>
            {(newKind === "key_result" ? objectives : krs).map(g =>
              <option key={g.id} value={g.id}>{g.title}</option>)}
          </select>
        )}
        <input value={newTitle} onChange={e => setNewTitle(e.target.value)}
          onKeyDown={e => { if (e.key === "Enter") add(); }}
          placeholder={`New ${newKind.replace("_", " ")}...`} />
        <button onClick={add} disabled={busy || !newTitle.trim()}>ADD</button>
      </div>

      {note && <div className="note">{note}</div>}

      <main className="list">
        {objectives.length === 0 && !busy && (
          <div className="empty">No objectives yet. Add one above, or tell Jarvis "add an objective to ship TriFlight by March".</div>
        )}
        {objectives.map(o => (
          <div key={o.id} className="obj">
            <div className="obj-head">
              <span className="obj-title">◆ {o.title}</span>
              <Bar p={o.progress} />
              <button className="x" onClick={() => drop(o.id)}>✕</button>
            </div>
            {krs.filter(k => k.parent_id === o.id).map(k => (
              <div key={k.id} className="kr">
                <div className="kr-head">
                  <span>├ {k.title}</span>
                  <Bar p={k.progress} />
                  <div className="prog-btns">
                    {[0, 0.25, 0.5, 0.75, 1].map(v =>
                      <button key={v} className={k.progress === v ? "pb on" : "pb"}
                        onClick={() => setProgress(k.id, v)}>{Math.round(v * 100)}</button>)}
                  </div>
                  <button className="x" onClick={() => drop(k.id)}>✕</button>
                </div>
                {actions.filter(a => a.parent_id === k.id).map(a => (
                  <div key={a.id} className="act">
                    <label>
                      <input type="checkbox" checked={a.status === "done"}
                        onChange={e => setProgress(a.id, e.target.checked ? 1 : 0)} />
                      <span className={a.status === "done" ? "done" : ""}>{a.title}</span>
                    </label>
                    <button className="x" onClick={() => drop(a.id)}>✕</button>
                  </div>
                ))}
              </div>
            ))}
          </div>
        ))}
      </main>

      <style jsx global>{`
        @import url('https://fonts.googleapis.com/css2?family=Orbitron:wght@400;600;700&family=IBM+Plex+Mono:wght@400;500&display=swap');
        *{box-sizing:border-box;margin:0;padding:0;}
        body{background:#00060a;color:#8ffcff;font-family:'IBM Plex Mono',monospace;}
        a{text-decoration:none;}
        .wrap{min-height:100vh;padding:16px clamp(12px,4vw,48px);}
        .top{display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:12px;border-bottom:1px solid rgba(0,200,255,.12);padding-bottom:12px;margin-bottom:16px;}
        .title{font-family:'Orbitron',sans-serif;font-weight:700;letter-spacing:5px;color:#00d4ff;font-size:16px;}
        .sub{font-size:10px;color:#3a8a9a;letter-spacing:2px;margin-top:3px;}
        .nav{display:flex;gap:2px;flex-wrap:wrap;}
        .nav a{font-family:'Orbitron',sans-serif;font-size:8px;letter-spacing:2px;color:#1a5a6a;padding:5px 9px;border:1px solid transparent;border-radius:3px;}
        .nav a:hover{color:#00ccee;border-color:rgba(0,200,255,.15);}
        .nav a.active{color:#00b8d4;border-color:rgba(0,200,255,.2);background:rgba(0,200,255,.05);}
        .add{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:14px;}
        .add select,.add input{height:34px;background:rgba(0,10,20,.8);border:1px solid rgba(0,200,255,.15);border-radius:5px;color:#c0e8f8;font-family:inherit;font-size:12px;padding:0 9px;outline:none;}
        .add input{flex:1;min-width:160px;}
        .add button{height:34px;padding:0 14px;border-radius:5px;cursor:pointer;background:transparent;border:1px solid rgba(0,200,255,.3);color:#00ccee;font-family:'Orbitron',sans-serif;letter-spacing:2px;font-size:11px;}
        .add button:disabled{opacity:.3;cursor:not-allowed;}
        .note{font-size:11px;color:#ffb080;background:rgba(20,6,4,.9);border:1px solid rgba(255,100,60,.2);padding:6px 10px;border-radius:4px;margin-bottom:12px;}
        .empty{color:#2a5a64;font-size:13px;padding:30px;text-align:center;line-height:1.6;}
        .obj{background:rgba(0,12,24,.7);border:1px solid rgba(0,200,255,.15);border-radius:8px;padding:12px;margin-bottom:12px;}
        .obj-head{display:flex;align-items:center;gap:12px;}
        .obj-title{font-family:'Orbitron',sans-serif;font-size:13px;color:#00d4ff;flex:1;}
        .kr{margin:10px 0 4px 16px;padding:8px;background:rgba(0,18,30,.5);border-left:2px solid rgba(0,200,255,.25);border-radius:0 5px 5px 0;}
        .kr-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:12.5px;color:#9ad8ea;}
        .kr-head>span:first-child{flex:1;min-width:120px;}
        .prog-btns{display:flex;gap:3px;}
        .pb{width:30px;height:24px;font-size:9px;background:rgba(0,10,20,.8);border:1px solid rgba(0,200,255,.15);color:#4a9aaa;border-radius:3px;cursor:pointer;}
        .pb.on{border-color:rgba(0,255,136,.45);color:#40e8a0;}
        .act{display:flex;align-items:center;justify-content:space-between;margin:5px 0 5px 18px;font-size:12px;}
        .act label{display:flex;align-items:center;gap:8px;cursor:pointer;}
        .act .done{text-decoration:line-through;color:#3a6a74;}
        .bar{position:relative;width:120px;height:14px;background:rgba(0,10,20,.8);border:1px solid rgba(0,200,255,.15);border-radius:7px;overflow:hidden;}
        .bar .fill{position:absolute;left:0;top:0;bottom:0;background:linear-gradient(90deg,#004466,#00d4ff);}
        .bar span{position:absolute;width:100%;text-align:center;font-size:8px;line-height:14px;color:#c8eef8;}
        .x{background:none;border:none;color:#3a7a8a;cursor:pointer;font-size:12px;padding:2px 4px;}
        .x:hover{color:#ff6644;}
      `}</style>
    </div>
  );
}
