"use client";

import { useState, useEffect, useCallback, useRef } from "react";

const API = "http://localhost:8000";
const USER_ID = 1;
const POLL_INTERVAL = 60_000; // 60s, and paused while the tab is hidden

// --- Types ---

interface Memory {
  id: number;
  content: string;
  category: string;
  created_at: string;
}

interface Task {
  id: number;
  title: string;
  due_date: string | null;
  priority: "low" | "medium" | "high";
  completed: boolean;
}

interface Event {
  id: number;
  title: string;
  start_time: string;
  location: string;
}

interface Conversation {
  id: number;
  messages: { role: string; content: string }[];
  created_at: string;
}

interface AgentLog {
  timestamp: string;
  agent: string;
  action: string;
  result: string;
  duration_ms: number;
}

// --- Fetch helpers ---

async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${API}${path}`);
  if (!res.ok) throw new Error(`${res.status} ${path}`);
  return res.json();
}

// --- Utilities ---

function fmtDate(iso: string) {
  return new Date(iso).toLocaleDateString("en-GB", {
    day: "2-digit", month: "short", year: "numeric",
  });
}

function fmtTime(iso: string) {
  return new Date(iso).toLocaleTimeString("en-GB", {
    hour: "2-digit", minute: "2-digit",
  });
}

function fmtDuration(ms: number) {
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)}s` : `${ms}ms`;
}

const PRIORITY_COLOR: Record<string, string> = {
  high: "text-[#ff4444]",
  medium: "text-[#ffaa00]",
  low: "text-[#39ff6a]",
};

// --- Badge ---
function Badge({ count }: { count: number }) {
  return (
    <span className="ml-2 px-1.5 py-0.5 text-[10px] font-mono bg-[#1a1a1a] border border-[#2a2a2a] text-[#666] rounded-sm">
      {count}
    </span>
  );
}

// --- Section card ---
function Card({
  title, count, children, className = "",
}: {
  title: string;
  count: number;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex flex-col border border-[#1e1e1e] bg-[#090909] rounded-sm ${className}`}>
      <div className="flex items-center px-4 py-3 border-b border-[#1a1a1a] shrink-0">
        <span className="text-[10px] tracking-[0.3em] uppercase font-mono text-[#444]">
          {title}
        </span>
        <Badge count={count} />
      </div>
      <div className="flex-1 overflow-y-auto p-3 space-y-1.5 min-h-0">
        {children}
      </div>
    </div>
  );
}

// --- Row primitives ---

function Row({ children, className = "" }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={`flex items-start gap-2 px-2 py-2 rounded-sm hover:bg-[#111] transition-colors group ${className}`}>
      {children}
    </div>
  );
}

function EmptyState({ label }: { label: string }) {
  return (
    <div className="flex items-center justify-center h-16 text-[11px] font-mono text-[#2a2a2a] tracking-widest uppercase">
      {label}
    </div>
  );
}

// --- Pulse indicator ---
function PulseIndicator({ active }: { active: boolean }) {
  return (
    <span
      className={`inline-block w-1.5 h-1.5 rounded-full shrink-0 mt-1 transition-colors duration-300 ${
        active ? "bg-[#39ff6a] shadow-[0_0_6px_rgba(57,255,106,0.8)]" : "bg-[#222]"
      }`}
    />
  );
}

// --- Memories section ---
function Memories({ memories, onDelete }: {
  memories: Memory[];
  onDelete: (id: number) => void;
}) {
  return (
    <Card title="Memories" count={memories.length} className="row-span-2">
      {memories.length === 0 ? (
        <EmptyState label="No memories stored" />
      ) : (
        memories.map((m) => (
          <Row key={m.id}>
            <span className="w-12 shrink-0 text-[9px] font-mono text-[#333] uppercase tracking-wider pt-0.5">
              {m.category}
            </span>
            <span className="flex-1 text-[11px] font-mono text-[#888] leading-relaxed">
              {m.content}
            </span>
            <button
              onClick={() => onDelete(m.id)}
              className="shrink-0 text-[#2a2a2a] hover:text-[#ff4444] text-[10px] font-mono transition-colors opacity-0 group-hover:opacity-100"
              aria-label="Delete memory"
            >
              ×
            </button>
          </Row>
        ))
      )}
    </Card>
  );
}

// --- Tasks section ---
function Tasks({ tasks, onToggle }: {
  tasks: Task[];
  onToggle: (id: number, completed: boolean) => void;
}) {
  return (
    <Card title="Tasks" count={tasks.filter((t) => !t.completed).length}>
      {tasks.length === 0 ? (
        <EmptyState label="No tasks" />
      ) : (
        tasks.map((t) => (
          <Row key={t.id} className={t.completed ? "opacity-30" : ""}>
            <button
              onClick={() => onToggle(t.id, !t.completed)}
              className="shrink-0 w-3.5 h-3.5 mt-0.5 border border-[#333] rounded-sm hover:border-[#39ff6a] transition-colors flex items-center justify-center"
            >
              {t.completed && (
                <span className="text-[#39ff6a] text-[9px] leading-none">✓</span>
              )}
            </button>
            <span className="flex-1 text-[11px] font-mono text-[#888] leading-relaxed">
              {t.title}
            </span>
            <div className="shrink-0 flex flex-col items-end gap-0.5">
              <span className={`text-[9px] font-mono uppercase tracking-wider ${PRIORITY_COLOR[t.priority]}`}>
                {t.priority}
              </span>
              {t.due_date && (
                <span className="text-[9px] font-mono text-[#333]">{fmtDate(t.due_date)}</span>
              )}
            </div>
          </Row>
        ))
      )}
    </Card>
  );
}

// --- Events section ---
function Events({ events }: { events: Event[] }) {
  return (
    <Card title="Events · 7d" count={events.length}>
      {events.length === 0 ? (
        <EmptyState label="No upcoming events" />
      ) : (
        events.map((e) => (
          <Row key={e.id}>
            <div className="shrink-0 flex flex-col items-center w-8">
              <span className="text-[10px] font-mono text-[#39ff6a]">{fmtTime(e.start_time)}</span>
              <span className="text-[9px] font-mono text-[#333]">{fmtDate(e.start_time)}</span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-[11px] font-mono text-[#888] truncate">{e.title}</div>
              {e.location && (
                <div className="text-[9px] font-mono text-[#333] truncate">{e.location}</div>
              )}
            </div>
          </Row>
        ))
      )}
    </Card>
  );
}

// --- Conversations section ---
function Conversations({ conversations }: { conversations: Conversation[] }) {
  return (
    <Card title="Recent Conversations" count={conversations.length}>
      {conversations.length === 0 ? (
        <EmptyState label="No conversations" />
      ) : (
        conversations.map((c) => {
          const last = c.messages[c.messages.length - 1];
          const preview = last?.content?.slice(0, 80) ?? "";
          return (
            <Row key={c.id}>
              <div className="flex-1 min-w-0">
                <div className="text-[11px] font-mono text-[#666] truncate">{preview}…</div>
                <div className="text-[9px] font-mono text-[#2a2a2a] mt-0.5">
                  {c.messages.length} msg · {fmtDate(c.created_at)}
                </div>
              </div>
            </Row>
          );
        })
      )}
    </Card>
  );
}

// --- Agent log section ---
function AgentLog({ logs }: { logs: AgentLog[] }) {
  return (
    <Card title="Agent Activity" count={logs.length} className="col-span-2">
      {logs.length === 0 ? (
        <EmptyState label="No activity recorded" />
      ) : (
        <div className="space-y-0">
          {logs.map((l, i) => (
            <div
              key={i}
              className="flex items-start gap-3 px-2 py-1.5 hover:bg-[#111] transition-colors font-mono text-[11px] border-b border-[#0f0f0f] last:border-0"
            >
              <span className="shrink-0 text-[#2a2a2a] w-14 text-right">{fmtTime(l.timestamp)}</span>
              <span className="shrink-0 w-16 text-[#39ff6a] uppercase tracking-wider text-[9px] pt-0.5">{l.agent}</span>
              <span className="flex-1 text-[#555] truncate">{l.action}</span>
              <span className="shrink-0 text-[#333] w-10 text-right">{fmtDuration(l.duration_ms)}</span>
              <span
                className={`shrink-0 w-1.5 h-1.5 rounded-full mt-1 ${
                  l.result === "ok" || l.result === "success"
                    ? "bg-[#39ff6a]"
                    : "bg-[#ff4444]"
                }`}
              />
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}

// --- Main dashboard ---

export default function Dashboard() {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [tasks, setTasks] = useState<Task[]>([]);
  const [events, setEvents] = useState<Event[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [logs, setLogs] = useState<AgentLog[]>([]);
  const [lastSync, setLastSync] = useState<Date | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchAll = useCallback(async () => {
    setSyncing(true);
    setError(null);
    try {
      const [mem, tsk, evt, conv, lgz] = await Promise.allSettled([
        apiFetch<Memory[]>(`/memories?user_id=${USER_ID}`),
        apiFetch<Task[]>(`/tasks?user_id=${USER_ID}`),
        apiFetch<Event[]>(`/events?user_id=${USER_ID}&days=7`),
        apiFetch<Conversation[]>(`/conversations?user_id=${USER_ID}&limit=10`),
        apiFetch<AgentLog[]>(`/agent-logs`),
      ]);

      if (mem.status === "fulfilled") setMemories(mem.value);
      if (tsk.status === "fulfilled") setTasks(tsk.value);
      if (evt.status === "fulfilled") setEvents(evt.value);
      if (conv.status === "fulfilled") setConversations(conv.value);
      if (lgz.status === "fulfilled") setLogs(lgz.value);

      setLastSync(new Date());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Fetch failed");
    } finally {
      setSyncing(false);
    }
  }, []);

  useEffect(() => {
    fetchAll();

    const startPolling = () => {
      if (timerRef.current) return;
      timerRef.current = setInterval(fetchAll, POLL_INTERVAL);
    };
    const stopPolling = () => {
      if (timerRef.current) { clearInterval(timerRef.current); timerRef.current = null; }
    };

    // Do not poll while the tab is in the background (saves CPU and Ollama load)
    const onVisibility = () => {
      if (document.hidden) { stopPolling(); }
      else { fetchAll(); startPolling(); }
    };

    startPolling();
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      stopPolling();
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, [fetchAll]);

  const deleteMemory = async (id: number) => {
    setMemories((prev) => prev.filter((m) => m.id !== id));
    await fetch(`${API}/memories/${id}`, { method: "DELETE" }).catch(() => {
      // Rollback on failure
      fetchAll();
    });
  };

  const toggleTask = async (id: number, completed: boolean) => {
    setTasks((prev) =>
      prev.map((t) => (t.id === id ? { ...t, completed } : t))
    );
    await fetch(`${API}/tasks/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ completed }),
    }).catch(() => fetchAll());
  };

  return (
    <div
      className="min-h-screen bg-[#060606] text-white flex flex-col"
      style={{ fontFamily: "'IBM Plex Mono', monospace" }}
    >
      {/* Scanline */}
      <div
        className="pointer-events-none fixed inset-0 z-50 opacity-[0.02]"
        style={{
          backgroundImage:
            "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(255,255,255,0.4) 2px, rgba(255,255,255,0.4) 4px)",
        }}
      />

      {/* Header */}
      <header className="shrink-0 flex items-center justify-between px-6 py-3 border-b border-[#161616]">
        <div className="flex items-center gap-3">
          <PulseIndicator active={!syncing} />
          <span className="text-[10px] tracking-[0.4em] uppercase text-[#39ff6a]">
            JARVIS OS
          </span>
          <span className="text-[10px] text-[#2a2a2a] tracking-widest">/ DASHBOARD</span>
        </div>

        <div className="flex items-center gap-4">
          {error && (
            <span className="text-[10px] font-mono text-[#ff4444]">ERR: {error}</span>
          )}
          {lastSync && (
            <span className="text-[10px] font-mono text-[#2a2a2a]">
              synced {fmtTime(lastSync.toISOString())}
            </span>
          )}
          <button
            onClick={fetchAll}
            disabled={syncing}
            className="text-[10px] font-mono tracking-[0.2em] uppercase text-[#333] hover:text-[#39ff6a] transition-colors disabled:opacity-30"
          >
            {syncing ? "SYNC..." : "REFRESH"}
          </button>
        </div>
      </header>

      {/* Grid */}
      <main className="flex-1 p-4 grid grid-cols-2 grid-rows-[auto_auto_auto] gap-3 min-h-0">
        {/* Row 1: Memories (tall, left) + Tasks + Events (right) */}
        <div className="row-span-2 flex flex-col max-h-[580px]">
          <Memories memories={memories} onDelete={deleteMemory} />
        </div>

        <div className="max-h-72">
          <Tasks tasks={tasks} onToggle={toggleTask} />
        </div>

        <div className="max-h-64">
          <Events events={events} />
        </div>

        {/* Row 2: Conversations */}
        <div className="max-h-52">
          <Conversations conversations={conversations} />
        </div>

        {/* Row 3: Agent log — full width */}
        <div className="col-span-2 max-h-48">
          <AgentLog logs={logs} />
        </div>
      </main>

      <style jsx global>{`
        @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&display=swap');
        * { box-sizing: border-box; margin: 0; padding: 0; }
        ::-webkit-scrollbar { width: 3px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: #1e1e1e; border-radius: 2px; }
      `}</style>
    </div>
  );
}
