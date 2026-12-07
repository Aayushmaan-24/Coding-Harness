import asyncio
import threading
import json
import uuid
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from backend.harness.agent_loop import run_agent
from backend.harness.llm_client import LLMClient
from backend.sandbox.sandbox_setup import create_sandbox, destroy_sandbox
from backend.sandbox.sandbox_executor import SandboxExecutor

router = APIRouter()

RUNS : dict[str, dict] = {}

class RunRequest(BaseModel):
    task: str

def _worker(run: dict) -> None:
    events = run['events']
    name = None

    try:
        name = create_sandbox()
        executor = SandboxExecutor(name)
        run_agent(run['task'], executor, LLMClient(), on_event=events.append)
        run['patch'] = executor.get_patch()
        events.append({
            "type" : "patch",
            "patch" : run["patch"],
        })

    except Exception as e:
        events.append({
            "type" : "error",
            "message" : str(e),
        })
    
    finally:
        if name:
            destroy_sandbox(name)
        run['finished'] = True

@router.post("/runs")
def create_run(req : RunRequest):
    run_id = uuid.uuid4().hex[:8]
    run = {
        "id" : run_id,
        "task" : run.task,
        "events" : [],
        "patch" : "",
        "finished" : False,
    }
    RUNS['run_id'] = run
    threading.Thread(target=_worker, args=(run, ), daemon=True).start()
    return {
        "run_id" : run_id
    }

@router.get("/runs/{run_id}")
def get_run(run_id : str):
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(404, 'run not found')
    return {
        "id" : run_id,
        "tasks" : run['task'],
        "finished" : run['finished'],
        "event_count" : len(run['events']) 
    }

@router.get("/runs/{run_id}/patch")
def get_patch(run_id : str):
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(404, 'run not found')
    return {
        "finished" : run['finished'],
        "patch" : run['patch'], 
    }

@router.get('runs/{run_id}/events')
async def stream_events(run_id: str):
    run = RUNS.get(run_id)
    if not run:
        raise HTTPException(404, 'run not found')
    
    async def gen():
        i = 0
        while True:
            finished = run['finished']
            while i < len(run['events']):
                yield f"data: {json.dumps(run['events'][i])}\n\n"
                i += 1
            if finished:
                break
            await asyncio.sleep(0.2)
    
    return StreamingResponse(gen(), media_type='text/event-stream')