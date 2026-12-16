import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import "./App.css";

const API = "http://127.0.0.1:8000";

const EXAMPLES = [
  { text: "Tell me the current date and kernel version of your sandbox by running commands.", multi: false },
  { text: "Write a function that reverses the words in a sentence, add tests for it, and run them.", multi: false },
  {
    text: "Build a small Python package with three independent modules (word count, vowel count, palindrome check), each with its own tests, then verify they work together.",
    multi: true,
  },
];

function prettyArgs(raw) {
  try {
    const a = JSON.parse(raw);
    return Object.entries(a).map(([k, v]) => `${k}: ${v}`).join("\n");
  } catch {
    return raw;
  }
}

function parseFiles(patch) {
  return [...patch.matchAll(/^diff --git a\/(.+?) b\//gm)].map((m) => m[1]);
}

function activityLabel(events) {
  const last = events[events.length - 1];
  if (!last) return "Starting";
  const who = last.agent ? ` (${last.agent})` : "";
  switch (last.type) {
    case "planning": return "Planning";
    case "plan": return "Running agents in parallel";
    case "tool_call": return `Running ${last.name}${who}`;
    case "merge": return "Merging changes";
    case "start":
    case "sandbox_ready": return "Setting up sandbox";
    default: return last.agent ? `Working${who}` : "Thinking";
  }
}

function downloadPatch(patch) {
  const url = URL.createObjectURL(new Blob([patch], { type: "text/plain" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = "changes.patch";
  a.click();
  URL.revokeObjectURL(url);
}

function agentHue(name) {
  return [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
}

function Badge({ a }) {
  if (!a) return null;
  return <span className="badge" style={{ background: `hsl(${agentHue(a)} 45% 28%)` }}>{a}</span>;
}

function Diff({ patch }) {
  return (
    <div className="diff">
      {patch.split("\n").map((line, i) => {
        let cls = "";
        if (line.startsWith("+++") || line.startsWith("---") || line.startsWith("diff ") || line.startsWith("index ")) cls = "meta";
        else if (line.startsWith("+")) cls = "add";
        else if (line.startsWith("-")) cls = "del";
        else if (line.startsWith("@@")) cls = "hunk";
        return <div key={i} className={cls}>{line || " "}</div>;
      })}
    </div>
  );
}

function Trace({ events }) {
  return (
    <div className="trace-body">
      {events.map((e, i) => {
        switch (e.type) {
          case "planning":
            return <div key={i} className="t-thought">Planning the work…</div>;
          case "plan":
            return (
              <div key={i} className="t-plan">
                <b>Plan</b>
                {e.subtasks.map((s) => (
                  <div key={s.id}><Badge a={s.id} />{s.title}<small>{s.files.join(", ")}</small></div>
                ))}
              </div>
            );
          case "thought":
            return <div key={i} className="t-thought"><Badge a={e.agent} />{e.text}</div>;
          case "tool_call":
            return (
              <div key={i} className="t-call">
                <Badge a={e.agent} /><span className="t-name">{e.name}</span>
                <pre>{prettyArgs(e.args)}</pre>
              </div>
            );
          case "tool_result":
            return <div key={i} className="t-result">{e.output}</div>;
          case "sandbox_ready":
            return <div key={i} className="t-thought">Sandbox ready in {e.seconds}s</div>;
          case "agent_done":
            return (
              <div key={i} className="t-thought">
                <Badge a={e.agent} />finished: {(e.summary || "").split("\n")[0].slice(0, 200)}
              </div>
            );
          case "agent_error":
            return (
              <div key={i} className="t-merge bad">
                <Badge a={e.agent} />{e.message || "stopped before finishing"}
              </div>
            );
          case "merge":
            return (
              <div key={i} className={`t-merge ${e.ok ? "good" : "bad"}`}>
                <Badge a={e.agent} />merge: {e.detail}
              </div>
            );
          default:
            return null;
        }
      })}
    </div>
  );
}

function Assistant({ m }) {
  const running = m.status === "running";
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!running) return;
    const t = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(t);
  }, [running]);

  const { events } = m;
  const done = events.find((e) => e.type === "done");
  const patchEv = events.find((e) => e.type === "patch");
  const err = events.find((e) => e.type === "error");
  const plan = events.find((e) => e.type === "plan");
  const steps = events.filter((e) => e.type === "tool_call").length;
  const secs = Math.max(0, Math.round(((m.endedAt ?? now) - m.startedAt) / 1000));
  const files = patchEv ? parseFiles(patchEv.patch) : [];
  const agents = plan ? `${plan.subtasks.length} agent${plan.subtasks.length === 1 ? "" : "s"} · ` : "";

  const label = running
    ? `${activityLabel(events)}… ${secs}s`
    : `Worked for ${secs}s · ${agents}${steps} tool call${steps === 1 ? "" : "s"}`;

  return (
    <div className="assistant">
      <details>
        <summary className="trace-sum">
          <span className={running ? "shimmer" : ""}>{label}</span>
          <span className="chev">›</span>
        </summary>
        <Trace events={events} />
      </details>

      {done && (
        <div className="answer md">
          <ReactMarkdown>{done.summary}</ReactMarkdown>
        </div>
      )}
      {err && <div className="error-box">{err.message}</div>}
      {!running && !done && !err && (
        <div className="error-box">The run ended without a result.</div>
      )}

      {patchEv && patchEv.patch.trim() && (
        <details className="changes" open>
          <summary>
            <span className="changes-title">
              {files.length} file{files.length === 1 ? "" : "s"} changed
              <small>{files.join(", ")}</small>
            </span>
            <span className="actions">
              <button onClick={(ev) => { ev.preventDefault(); navigator.clipboard.writeText(patchEv.patch); }}>Copy</button>
              <button onClick={(ev) => { ev.preventDefault(); downloadPatch(patchEv.patch); }}>Download .patch</button>
            </span>
          </summary>
          <Diff patch={patchEv.patch} />
        </details>
      )}
    </div>
  );
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [running, setRunning] = useState(false);
  const [multi, setMulti] = useState(false);
  const esRef = useRef(null);
  const endRef = useRef(null);
  const taRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  useEffect(() => {
    const el = taRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = Math.min(el.scrollHeight, 200) + "px";
  }, [input]);

  function patchMsg(id, fn) {
    setMessages((prev) => prev.map((m) => (m.id === id ? fn(m) : m)));
  }

  async function send(text, multiOverride) {
    const prompt = text.trim();
    if (!prompt || running) return;
    const useMulti = multiOverride ?? multi;
    if (multiOverride !== undefined) setMulti(multiOverride);

    const aid = crypto.randomUUID();
    setMessages((prev) => [
      ...prev,
      { id: crypto.randomUUID(), role: "user", text: prompt },
      { id: aid, role: "assistant", events: [], status: "running", startedAt: Date.now(), endedAt: null },
    ]);
    setInput("");
    setRunning(true);

    const finish = () => {
      patchMsg(aid, (m) => ({ ...m, status: "done", endedAt: Date.now() }));
      setRunning(false);
    };

    try {
      const res = await fetch(`${API}/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ task: prompt, mode: useMulti ? "multi" : "single" }),
      });
      if (!res.ok) throw new Error(`Server returned ${res.status}`);
      const { run_id } = await res.json();

      const es = new EventSource(`${API}/runs/${run_id}/events`);
      esRef.current = es;
      es.onmessage = (ev) =>
        patchMsg(aid, (m) => ({ ...m, events: [...m.events, JSON.parse(ev.data)] }));
      // The server closes the stream when the run ends; close here too or
      // EventSource will reconnect and replay everything.
      es.onerror = () => {
        es.close();
        finish();
      };
    } catch (err) {
      patchMsg(aid, (m) => ({ ...m, events: [{ type: "error", message: String(err) }] }));
      finish();
    }
  }

  function newChat() {
    esRef.current?.close();
    setMessages([]);
    setRunning(false);
  }

  return (
    <div className="app">
      <div className="topbar">
        <span className="brand">Agent Harness</span>
        <button className="new" onClick={newChat}>New chat</button>
      </div>

      <div className="thread">
        <div className="col">
          {messages.length === 0 && (
            <div className="empty">
              <h1>What should the agent do?</h1>
              <div className="examples">
                {EXAMPLES.map((ex) => (
                  <button key={ex.text} className="example" onClick={() => send(ex.text, ex.multi)}>
                    {ex.multi ? "⚡ " : ""}{ex.text}
                  </button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} className="user-row">
                <div className="user-bubble">{m.text}</div>
              </div>
            ) : (
              <Assistant key={m.id} m={m} />
            )
          )}
          <div ref={endRef} />
        </div>
      </div>

      <div className="composer-wrap">
        <div className="composer">
          <button
            className={`mode ${multi ? "on" : ""}`}
            onClick={() => setMulti((v) => !v)}
            title="Plan, split across parallel agents, merge and verify"
          >
            ⚡ Multi-agent
          </button>
          <textarea
            ref={taRef}
            rows={1}
            placeholder="Give the agent a task…"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
          />
          <button className="send" disabled={running || !input.trim()} onClick={() => send(input)}>↑</button>
        </div>
        <div className="hint">
          {multi
            ? "Multi-agent: a planner splits the task across parallel sandboxes, merges their patches, then a verifier checks the result."
            : "Runs in an isolated sandbox. Each message is a separate run."}
        </div>
      </div>
    </div>
  );
}