import json
from backend.harness.llm_client import LLMClient
from backend.harness.tools import TOOLS
from backend.harness.execute_tools import execute_tool
from backend.sandbox.sandbox_executor import SandboxExecutor

SYSTEM_PROMPT = """You are an autonomous coding agent working inside a sandboxed Linux container.
Your workspace is /workspace. Use the tools to inspect files, write code, run it, and fix errors.
Work step by step. Always run your code to verify it works before finishing.
When the task is complete, reply with a short summary and do not call any more tools."""

def run_agent(task : str, executor: SandboxExecutor, llm: LLMClient, max_step: int = 15, on_event = None) -> str:
    emit = on_event or (lambda e: None)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task},
    ]
    emit({"type": "start", "task": task})

    for step in range(1, max_step+1):
        msg = llm.chat(messages, tools = TOOLS)
        if msg.content and msg.tool_calls:
            emit({"type": "thought", "step": step, "text": msg.content})
        
        # No tool calls -> the agent considers the task finished.
        if not msg.tool_calls:
            emit({"type": "done", "step": step, "summary": msg.content or ""})
            return msg.content or ""
        
        # Record the assistant turn exactly as the API expects it.
        messages.append({
            "role" : "assistant",
            "content" : msg.content or "",
            "tool_calls" : [
                {
                    "id" : tc.id,
                    "type" : "function",
                    "function" : {
                        "name" : tc.function.name,
                        "arguments" : tc.function.arguments,
                    },
                }
                for tc in msg.tool_calls
            ],
        })

        # Run each tool and feed the result back.
        for tc in msg.tool_calls:
            name, args = tc.function.name, tc.function.arguments
            emit({"type" : "tool_call", "step" : step, "name":name, "args":args})
            result = execute_tool(executor, name, args)
            emit({"type" : "tool_result", "step" : step, "name" : name, "output" : result})
            messages.append({
                "role" : "tool",
                "tool_call_id" : tc.id,
                "content" : result,
            })

    emit({"type": "error", "message": f"Stopped after {max_step} steps"})
    return "Stopped: step limit reached."