# Cloud-Native AI Coding Agent Harness

A harness that turns an LLM into a coding agent. You give it a task in a chat UI; it works inside isolated Docker sandboxes (reading files, writing code, running commands and tests), streams every step live to the browser, and hands back a git diff of what it changed. A multi-agent mode splits a task across parallel sandboxes, merges the results and verifies them.

![demo](docs/demo.png)

## What it does

- **Agent loop.** The LLM chooses tools (`run_command`, `read_file`, `write_file`, `list_dir`); the harness executes them in a sandbox and feeds the results back, repeating until the task is done or a step limit is hit.
- **Multi-agent orchestration.** A planner splits a task into up to 3 independent subtasks; each runs in its own sandbox in parallel; their patches are merged file by file and a verifier agent runs the combined result and fixes integration problems.
- **Isolated sandboxes.** Every agent gets its own Docker container with memory and CPU limits and a 60s default per-command timeout. Nothing touches the host.
- **Patch delivery.** The workspace is a git repo with a baseline commit; when a run ends, the harness returns `git diff` of everything the agent changed (Python and Node caches are excluded).
- **Live streaming.** Events (plan, reasoning, tool calls, terminal output, merge results, the final answer, the patch) stream to the UI over Server-Sent Events.
- **Persistence.** Runs and events are stored in SQLite, so history survives server restarts and finished runs can be replayed.
- **Bounded concurrency and rate-limit handling.** A worker pool limits how many sandboxes run at once, a global limiter caps simultaneous LLM calls, and rate-limited calls wait and retry with jitter.
- **Fast startup.** A prebuilt sandbox image plus a host-side repository cache keep sandbox startup low (see numbers below).
- **Chat-style control plane.** A React UI shows the final answer like a chat app, with the agents' work behind a collapsible "Worked for Ns · N agents · N tool calls" trace, per-agent badges, and a changes card with copy and download-patch buttons.
- **Provider-agnostic.** Works with any OpenAI-compatible API; developed against Groq's free tier, with a Gemini endpoint also supported.

## Architecture

```mermaid
flowchart LR
    UI["React UI"] -- "POST /runs (single | multi)" --> API["FastAPI controller"]
    UI -- "SSE /runs/{id}/events" --> API
    API --> POOL["Worker pool (bounded)"]
    POOL --> LOOP["Agent loop (single mode)"]
    POOL --> BRAIN["Orchestrator (multi mode)"]
    BRAIN --> PLAN["Planner"]
    BRAIN --> SUBS["Sub-agents a1..a3, one sandbox each"]
    BRAIN --> VER["Verifier agent"]
    LOOP <--> LLM["LLM API (throttled)"]
    SUBS <--> LLM
    PLAN <--> LLM
    VER <--> LLM
    LOOP --> SBX["Docker sandboxes"]
    SUBS --> SBX
    VER --> SBX
    SBX -. "read-only mount" .-> CACHE["Repo mirror cache"]
    LOOP -- "events" --> DB[("SQLite")]
    BRAIN -- "events" --> DB
    API -- "reads events" --> DB
```

**Single-agent run**

1. `POST /runs` stores the run in SQLite and submits it to the worker pool.
2. A worker starts a container from the prebuilt image and creates a git baseline (or clones a cached repo).
3. The agent loop sends the conversation and tool schemas to the LLM. If the reply contains tool calls, each one runs inside the container and its output is appended to the conversation. This repeats until the model replies without tool calls.
4. Every step is written to the `events` table as it happens; the SSE endpoint streams new rows to the browser.
5. At the end, the harness saves `git diff` as the patch, destroys the container and marks the run finished.

**Multi-agent run (`"mode": "multi"`)**

1. **Plan.** The orchestrator starts a base sandbox, lists the repo's files and asks the LLM for 1-3 independent subtasks with disjoint file ownership. If the plan cannot be parsed, it falls back to a single subtask.
2. **Fan out.** Each subtask runs its own agent loop in its own sandbox, in parallel.
3. **Merge.** Each agent's patch is applied to the base sandbox file by file; a conflicting file is skipped (and reported) without discarding the rest of that agent's work.
4. **Verify.** A verifier agent inspects the merged workspace, runs the code and tests, fixes integration problems and writes the final answer. If the verifier fails, the merged patch is still returned, marked unverified.
5. **Deliver.** The base sandbox's `git diff` is the combined patch.

## Project structure

```
backend/
  main.py                 FastAPI app, startup cleanup
  controller/routes.py    HTTP API, worker pool, SSE streaming
  brain/
    orchestrator.py       Planner, parallel sub-agents, patch merge, verifier
  harness/
    agent_loop.py         The loop: LLM call -> tool calls -> results -> repeat
    llm_client.py         OpenAI-compatible client with throttling and retries
    tools.py              Tool schemas shown to the model
    execute_tools.py      Routes tool calls to the sandbox
  sandbox/
    sandbox_setup.py      Create / destroy containers, git baseline, stale cleanup
    sandbox_executor.py   Exec commands, read/write files, get / apply patches
    repo_cache.py         Host-side mirror cache for GitHub repos
  db/database.py          SQLite storage for runs and events
docker/sandbox.Dockerfile Prebuilt sandbox image (Python + git)
frontend/                 React (Vite) chat UI
scripts/load_test.py      Concurrency load test against the API
```

## Getting started

**Prerequisites:** Python 3.11+, Node 18+, Docker (Docker Desktop or OrbStack), and a free API key from [Groq](https://console.groq.com/keys) or [Google AI Studio](https://aistudio.google.com/apikey).

```bash
# 1. Backend dependencies
python -m venv .venv
source .venv/bin/activate
pip install openai python-dotenv fastapi uvicorn

# 2. Configuration
cp .env.example .env        # then add your key(s)

# 3. Build the sandbox image (once)
docker build -t harness-sandbox:latest -f docker/sandbox.Dockerfile .

# 4. Start the backend
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

# 5. Start the frontend (second terminal)
cd frontend
npm install
npm run dev
```

Open the address Vite prints (usually http://localhost:5173). Use the **Multi-agent** toggle next to the input box for orchestrated runs.

### Configuration (`.env` and environment)

| Variable | Purpose | Default |
|---|---|---|
| `LLM_PROVIDER` | `groq` or `gemini` | `groq` |
| `GROQ_API_KEY` / `GEMINI_API_KEY` | API key for the chosen provider | |
| `GROQ_MODEL` | Model name (must support tool calling), e.g. `openai/gpt-oss-120b` | |
| `GEMINI_MODEL` | Model name, e.g. `gemini-2.5-flash` | |
| `MAX_CONCURRENT_RUNS` | Max runs executing at once | `4` |
| `MAX_PARALLEL_AGENTS` | Max sub-agents running in parallel within one multi-agent run | `3` |
| `MAX_INFLIGHT_LLM_CALLS` | Max simultaneous LLM calls across all agents | `2` |

Model names change over time; check your provider's model list for what your key can access.

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/runs` | Start a run. Body: `{"task": "...", "mode": "single" or "multi", "repo_url": "https://github.com/owner/repo"}` (`mode` defaults to `single`; `repo_url` is optional) |
| `GET` | `/runs/{id}` | Run status |
| `GET` | `/runs/{id}/events` | Server-Sent Events stream; replays history, then follows live |
| `GET` | `/runs/{id}/patch` | Final `git diff` |

Event types: `start`, `sandbox_ready`, `thought`, `tool_call`, `tool_result`, `done`, `patch`, `error`. Multi-agent runs add `planning`, `plan`, `merge`, and tag sub-agent events with an `agent` field (`agent_start`, `agent_done`, `agent_error`).

Interactive docs are served at `/docs`.

## Measured results

Measured on a MacBook with OrbStack, using Groq's free tier.

**Sandbox startup**

| Scenario | Startup |
|---|---|
| Empty workspace (prebuilt image) | ~0.5 s |
| GitHub repo, cold (first mirror clone of a small repo) | ~6.8 s |
| GitHub repo, warm (mirror refresh) | ~1.5 s |
| GitHub repo, warm within refresh window | ~0.2 s |

**Concurrency** (single-agent runs, pool limit of 4 sandboxes)

| Concurrent runs | Succeeded | Total time | Median latency |
|---|---|---|---|
| 5 | 5/5 | 50 s | 23 s |
| 10 | 10/10 | 143 s | 68 s |

A 20-run test could not be completed: the provider's free-tier cap (100 requests per day for the model used) was exhausted. On this tier, throughput is bounded by the LLM provider's rate limits, not by the sandboxes.

**Multi-agent example.** Given "build three independent text-utility modules with their own tests", the planner split the work across 3 parallel agents; their patches merged into one combined diff of 7 files (3 modules, 3 test files, package `__init__.py`), which the verifier then checked.

## Security notes

- Agent commands run only inside containers (512 MB memory, 1 CPU, per-command timeout). Containers currently have default Docker networking.
- Only `https://github.com/...` URLs are accepted for repositories, and only public repos are supported.
- CORS is open for local development; restrict it before any deployment.
- There is no authentication; this is a local development tool.

## Limitations and roadmap

- Each message is an independent run; the agent has no memory between runs.
- Parallel agents that edit the same file conflict; the merge keeps the first version and the verifier reconciles the rest. Plan quality depends on the model.
- The load test is incomplete beyond 10 concurrent runs because of provider quotas.
- No stop/cancel button yet.
- Private repositories are not supported.
- In-process worker pool: a single server process, no distributed queue.
- Planned: re-running the load test at 20+ runs on a higher-quota provider, run-history sidebar, conversation memory, network-restricted sandboxes.
