import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor

from backend.harness.agent_loop import run_agent
from backend.harness.llm_client import LLMClient
from backend.sandbox.sandbox_executor import SandboxExecutor
from backend.sandbox.sandbox_setup import create_sandbox, destroy_sandbox

MAX_SUBTASKS = 3
MAX_PARALLEL_AGENTS = int(os.getenv("MAX_PARALLEL_AGENTS", "3"))

PLANNER_PROMPT = """You are the planner of a multi-agent coding system.
Split the user's task into 1 to __N__ subtasks that separate agents can work on IN PARALLEL, each in its own copy of the workspace.
Rules:
- Subtasks must not depend on each other's output and must touch DIFFERENT files. List the files each one owns.
- When the task names several separate modules, files or components, give each one its own subtask.
- If subtasks must work together, define the exact interface (file names, function names, signatures, data formats) in the instructions of EVERY subtask that needs it.
- If the task is small or cannot be split cleanly, return exactly ONE subtask.
- Write each subtask's instructions so an agent with no other context can complete them.
Reply with JSON only, no prose, in this shape:
{"subtasks": [{"id": "a1", "title": "short title", "files": ["path.py"], "instructions": "..."}]}"""

# Sub-agent lifecycle events are renamed so the UI can tell them apart from
# the orchestrator's own "done" (the final answer) and "error" (run failed).
RENAME = {"start": "agent_start", "done": "agent_done", "error": "agent_error"}


def tagged(emit, agent: str):
    def _emit(event: dict) -> None:
        ev = dict(event, agent=agent)
        ev["type"] = RENAME.get(ev["type"], ev["type"])
        emit(ev)
    return _emit


def make_plan(llm: LLMClient, task: str, tree: str) -> list[dict]:
    user = (
        f"Task:\n{task}\n\n"
        f"Existing files in the repository:\n{tree.strip() or '(empty workspace)'}"
    )
    try:
        msg = llm.chat([
            {"role": "system", "content": PLANNER_PROMPT.replace("__N__", str(MAX_SUBTASKS))},
            {"role": "user", "content": user},
        ])
        match = re.search(r"\{.*\}", msg.content or "", re.DOTALL)
        data = json.loads(match.group(0))
        plan = []
        for i, s in enumerate(data["subtasks"][:MAX_SUBTASKS], 1):
            plan.append({
                "id": f"a{i}",
                "title": str(s.get("title") or f"Subtask {i}"),
                "files": [str(f) for f in s.get("files", [])],
                "instructions": str(s["instructions"]),
            })
        if plan:
            return plan
    except Exception:
        pass  # fall back to a single agent doing the whole task
    return [{"id": "a1", "title": "Complete the task", "files": [], "instructions": task}]


def _run_subtask(st: dict, task: str, repo_url: str | None, emit) -> dict:
    files = ", ".join(st["files"]) or "the files your subtask needs"
    prompt = (
        "You are one of several agents working in parallel on a larger task. "
        "Other agents handle the other parts; do ONLY your part.\n\n"
        f"Overall task: {task}\n\n"
        f"Your subtask: {st['title']}\n{st['instructions']}\n\n"
        f"Only create or modify these files: {files}. Run your code to verify it works."
    )
    name = None
    try:
        name = create_sandbox(repo_url=repo_url)
        ex = SandboxExecutor(name)
        # positional args: task, executor, llm, max_steps, on_event
        summary = run_agent(prompt, ex, LLMClient(), 12, tagged(emit, st["id"]))
        return {**st, "summary": summary, "patch": ex.get_patch(), "ok": True}
    except Exception as e:
        emit({"type": "agent_error", "agent": st["id"], "message": str(e)})
        return {**st, "summary": "", "patch": "", "ok": False}
    finally:
        if name:
            destroy_sandbox(name)


def run_orchestrated(task: str, repo_url: str | None, emit) -> str:
    """Plan -> parallel agents -> merge -> verify. Returns the final combined patch."""
    llm = LLMClient()
    base = None
    try:
        t0 = time.time()
        base = create_sandbox(repo_url=repo_url)
        emit({"type": "sandbox_ready", "seconds": round(time.time() - t0, 2)})
        ex = SandboxExecutor(base)

        emit({"type": "planning"})
        tree = ex.run("git ls-files | head -200")["output"]
        plan = make_plan(llm, task, tree)
        emit({"type": "plan",
              "subtasks": [{k: s[k] for k in ("id", "title", "files")} for s in plan]})

        with ThreadPoolExecutor(max_workers=MAX_PARALLEL_AGENTS) as pool:
            results = list(pool.map(lambda s: _run_subtask(s, task, repo_url, emit), plan))

        notes = []
        for r in results:
            if not r["patch"].strip():
                ok, detail = False, "produced no changes"
            else:
                res = ex.apply_patch(r["patch"])
                ok = res["exit_code"] == 0
                detail = "applied cleanly" if ok else res["output"].strip()[:300]
            emit({"type": "merge", "agent": r["id"], "title": r["title"], "ok": ok, "detail": detail})
            notes.append(f"- {r['id']} ({r['title']}): {detail}. Agent said: {r['summary'][:400]}")

        verify_prompt = (
            f"Several agents worked in parallel on this task:\n{task}\n\n"
            "Their changes have been merged into /workspace. Merge report:\n"
            + "\n".join(notes)
            + "\n\nInspect the merged result, run it (and any tests) to verify the parts "
              "work together, fix any integration problems or missing pieces, then reply "
              "with a short summary for the user: what was built and how to run it."
        )
        try:
            summary = run_agent(verify_prompt, ex, llm, 12, tagged(emit, "verifier"))
        except Exception as e:
            summary = f"The verifier could not finish ({e}). The merged changes below are unverified."
        emit({"type": "done", "summary": summary})
        return ex.get_patch()
    finally:
        if base:
            destroy_sandbox(base)