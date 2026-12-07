import json
from backend.sandbox.sandbox_executor import SandboxExecutor

def execute_tool(executor : SandboxExecutor, name: str, raw_args: str) -> str:
    """
    Run one tool call from the LLM and return a string result for it to read.
    """

    try:
        args = json.loads(raw_args) if raw_args else {}
    except json.JSONDecodeError:
        return "Error : Tool arguemnts were invalid JSON"


    try:
        if name == "run_command":
            r = executor.run(args["command"], args.get("timeout", 60))
        elif name == "read_file":
            r = executor.read_file(args["path"])
        elif name == "write_file":
            r = executor.write_file(args["path"], args["content"])
        elif name == "list_dir":
            r = executor.list_dir(args.get("path", "."))
        else:
            return f"Error: unknown tool '{name}'."
    except KeyError as e:
        return f"Error: missing argument {e}."

    return f"[exit_code={r['exit_code']}]\n{r['output']}"
    