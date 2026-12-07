from backend.harness.llm_client import LLMClient
from backend.sandbox.sandbox_executor import SandboxExecutor
from backend.harness.agent_loop import run_agent
from backend.sandbox.sandbox_setup import create_sandbox, destroy_sandbox

def show(e):
    t = e['type']
    if t == 'thought':
        print(f"\n💭 {e['text']}")
    elif t == 'tool_call':
        print(f"\n🔧 {e['name']} {e['args'][:200]}")
    elif t == 'tool_result':
        print(f"   ↳ {e['output'][:300]}")
    elif t in ("done", "error"):
        print(f"\n✅ {e.get('summary') or e.get('message')}")

task = (
    "Create fizzbuzz.py that prints FizzBuzz for numbers 1 to 15, "
    "run it, and confirm the output is correct."
)

name = create_sandbox()
try:
    run_agent(task, SandboxExecutor(name), LLMClient(), on_event = show)
finally:
    destroy_sandbox(name)