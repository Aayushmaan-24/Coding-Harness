import asyncio
import json
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from backend.brain.orchestrator import run_orchestrated
from backend.db import database as db
from backend.harness.agent_loop import run_agent
from backend.harness.llm_client import LLMClient
from backend.sandbox.sandbox_setup import create_sandbox, destroy_sandbox
from backend.sandbox.sandbox_executor import SandboxExecutor

router = APIRouter()

POOL = ThreadPoolExecutor(max_workers=int(os.getenv("MAX_CONCURRENT_RUNS", "4")))


class RunRequest(BaseModel):
    task: str
    repo_url: str | None = None
    mode: str = "single"  # "single" or "multi"


def _worker(run_id: str, task: str, repo_url: str | None, mode: str) -> None:
    def emit(event: dict) -> None:
        db.add_event(run_id, event)

    name = None
    status = "error"
    patch = ""
    try:
        if mode == "multi":
            patch = run_orchestrated(task, repo_url, emit)
        else:
            t0 = time.time()
            name = create_sandbox(repo_url=repo_url)
            emit({"type": "sandbox_ready", "seconds": round(time.time() - t0, 2)})
            executor = SandboxExecutor(name)
            run_agent(task, executor, LLMClient(), on_event=emit)
            patch = executor.get_patch()
        emit({"type": "patch", "patch": patch})
        status = "done"
    except Exception as e:
        emit({"type": "error", "message": str(e)})
    finally:
        if name:
            destroy_sandbox(name)
        db.finish_run(run_id, status, patch)


@router.post("/runs")
def create_run(req: RunRequest):
    run_id = uuid.uuid4().hex[:8]
    db.create_run(run_id, req.task)
    POOL.submit(_worker, run_id, req.task, req.repo_url, req.mode)
    return {"run_id": run_id}


@router.get("/runs/{run_id}")
def get_run(run_id: str):
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return {"id": run["id"], "task": run["task"], "status": run["status"]}


@router.get("/runs/{run_id}/patch")
def get_patch(run_id: str):
    run = db.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return {"status": run["status"], "patch": run["patch"]}


@router.get("/runs/{run_id}/events")
async def stream_events(run_id: str):
    if not db.get_run(run_id):
        raise HTTPException(404, "run not found")

    async def gen():
        next_seq = 0
        while True:
            finished = db.get_run(run_id)["status"] != "running"  # read BEFORE draining
            for seq, event in db.get_events(run_id, next_seq):
                yield f"data: {json.dumps(event)}\n\n"
                next_seq = seq + 1
            if finished:
                break
            await asyncio.sleep(0.3)

    return StreamingResponse(gen(), media_type="text/event-stream")