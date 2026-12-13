# Cloud-Native AI Coding Agent Harness

A harness that turns an LLM into a coding agent. You give it a task in a chat UI; it works inside an isolated Docker sandbox (reading files, writing code, running commands and tests), streams every step live to the browser, and hands back a git diff of what it changed.

![demo](docs/demo.png)

## What it does

- **Agent loop.** The LLM chooses tools (`run_command`, `read_file`, `write_file`, `list_dir`); the harness executes them in a sandbox and feeds the results back, repeating until the task is done or a step limit is hit.
- **Isolated sandboxes.** Every run gets its own Docker container with memory and CPU limits and a 60s default per-command timeout. Nothing touches the host.
- **Patch delivery.** The workspace is a git repo with a baseline commit; when the run ends, the harness returns `git diff` of everything the agent changed.
- **Live streaming.** Events (reasoning, tool calls, terminal output, the final answer, the patch) stream to the UI over Server-Sent Events.
- **Persistence.** Runs and events are stored in SQLite, so history survives server restarts and finished runs can be replayed.
- **Bounded concurrency.** A worker pool limits how many sandboxes run at once; extra runs wait in the queue.
- **Fast startup.** A prebuilt sandbox image plus a host-side repository cache keep sandbox startup low (see numbers below).
- **Chat-style control plane.** A React UI shows the final answer like a chat app, with the agent's work behind a collapsible "Worked for Ns · N tool calls" trace and a changes card with copy and download-patch buttons.
- **Provider-agnostic.** Works with any OpenAI-compatible API; tested with Groq and Gemini free tiers.

## Architecture

```mermaid
flowchart LR
    UI["React UI"] -- "POST /runs" --> API["FastAPI controller"]
    UI -- "SSE /runs/{id}/events" --> API
    API --> POOL["Worker pool (bounded)"]
    POOL --> LOOP["Agent loop"]
    LOOP <--> LLM["LLM API (Groq / Gemini)"]
    LOOP --> TOOLS["Tool executor"]
    TOOLS --> SBX["Docker sandbox"]
    SBX -. "read-only mount" .-> CACHE["Repo mirror cache"]
    LOOP -- "events" --> DB[("SQLite")]
    API -- "reads events" --> DB
```

**One run, step by step**

1. `POST /runs` stores the run in SQLite and submits it to the worker pool.
2. A worker starts a container from the prebuilt image and creates a git baseline (or clones a cached repo).
3. The agent loop sends the conversation and tool schemas to the LLM. If the reply contains tool calls, each one runs inside the container and its output is appended to the conversation. This repeats until the model replies without tool calls.
4. Every step is written to the `events` table as it happens; the SSE endpoint streams new rows to the browser.
5. At the end, the harness saves `git diff` as the patch, destroys the container and marks the run finished.

## Project structure

```
backend/
  main.py                 FastAPI app, startup cleanup
  controller/routes.py    HTTP API, worker pool, SSE streaming
  harness/
    agent_loop.py         The loop: LLM call -> tool calls -> results -> repeat
    llm_client.py         OpenAI-compatible client (Groq / Gemini)
    tools.py              Tool schemas shown to the model
    execute_tools.py      Routes tool calls to the sandbox
  sandbox/
    sandbox_setup.py      Create / destroy containers, stale cleanup
    sandbox_executor.py   Exec commands, read/write files, get patch
    repo_cache.py         Host-side mirror cache for GitHub repos
  db/database.py          SQLite storage for runs and events
  brain/                  Reserved for a future multi-agent orchestrator
docker/sandbox.Dockerfile Prebuilt sandbox image (Python + git)
frontend/                 React (Vite) chat UI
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

Open the address Vite prints (usually http://localhost:5173).

### Configuration (`.env`)

| Variable | Purpose | Example |
|---|---|---|
| `LLM_PROVIDER` | `groq` or `gemini` | `groq` |
| `GROQ_API_KEY` / `GEMINI_API_KEY` | API key for the chosen provider | |
| `GROQ_MODEL` | Model name (must support tool calling) | `openai/gpt-oss-120b` |
| `GEMINI_MODEL` | Model name | `gemini-2.5-flash` |
| `MAX_CONCURRENT_RUNS` | Max sandboxes running at once (default 4) | `4` |

Model names change over time. Use `backend/harness/list_models.py` to list what your key can access.

## API

| Method | Path | Description |
|---|---|---|
| `POST` | `/runs` | Start a run. Body: `{"task": "...", "repo_url": "https://github.com/owner/repo"}` (`repo_url` optional) |
| `GET` | `/runs/{id}` | Run status |
| `GET` | `/runs/{id}/events` | Server-Sent Events stream; replays history, then follows live |
| `GET` | `/runs/{id}/patch` | Final `git diff` |

Event types: `start`, `sandbox_ready`, `thought`, `tool_call`, `tool_result`, `done`, `patch`, `error`.

Interactive docs are served at `/docs`.

## Measured results

Measured on a MacBook with OrbStack, using the free Groq tier:

| Scenario | Sandbox startup |
|---|---|
| Empty workspace (prebuilt image) | ~0.5 s |
| GitHub repo, cold (first mirror clone of a small repo) | ~6.8 s |
| GitHub repo, warm (mirror refresh) | ~1.5 s |
| GitHub repo, warm within refresh window | ~0.2 s |

Concurrency has been verified with a small batch (5 runs submitted against a limit of 2, with at most 2 sandboxes alive at once). It has not been load-tested at larger scale.

## Security notes

- Agent commands run only inside containers (512 MB memory, 1 CPU, per-command timeout). Containers currently have default Docker networking.
- Only `https://github.com/...` URLs are accepted for repositories, and only public repos are supported.
- CORS is open for local development; restrict it before any deployment.
- There is no authentication; this is a local development tool.

## Limitations and roadmap

- Each message is an independent run; the agent has no memory between runs.
- No stop/cancel button yet.
- Private repositories are not supported.
- In-process worker pool: a single server process, no distributed queue.
- Planned: load testing at higher concurrency, run-history sidebar, conversation memory, network-restricted sandboxes, multi-agent orchestration in `brain/`.