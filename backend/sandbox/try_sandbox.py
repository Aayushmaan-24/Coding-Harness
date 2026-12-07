from backend.sandbox.sandbox_setup import create_sandbox, destroy_sandbox
from backend.sandbox.sandbox_executor import SandboxExecutor
from backend.harness.execute_tools import execute_tool
import json

name = create_sandbox()
print(f"Container: {name}")
executor = SandboxExecutor(name)

try:
    print(execute_tool(executor, "write_file", json.dumps({"path": "hello.py", "content": "print('hi from sandbox')"})))
    print(execute_tool(executor, "run_command", json.dumps({"command":"python hello.py"})))
    print(execute_tool(executor, "list_dir", "{}"))
    print(execute_tool(executor, "run_command", json.dumps({"command":"sleep 10", "timeout":2})))
finally:
    destroy_sandbox(name)
    print("Destroyed successfully!")
