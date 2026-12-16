import subprocess

MAX_OUTPUT = 10000

def _clip(text: str) -> str:
    if len(text) <= MAX_OUTPUT:
        return text
    return text[:MAX_OUTPUT] + f"\n...[truncated {len(text) - MAX_OUTPUT} characters]"


class SandboxExecutor:

    def __init__(self, container: str):
        self.container = container

    def run(self, command: str, timeout: int = 60) -> dict:
        """
        Run a shell command inside a container from /workspace directory and return the output and error messages.
        """
        try:
            p = subprocess.run(
                ["docker", "exec", "-w", "/workspace", self.container,
                "timeout", str(timeout), "bash", "-c", command],
                capture_output=True,
                text=True,
                timeout = timeout+5,
            )
        except subprocess.TimeoutExpired:
            return {
                "exit_code" : -1,
                "output" : "command timed out",
            }
        
        out = (p.stdout or "") + (p.stderr or "")
        if p.returncode == 124:
            out += f"\n[killed: exceeded {timeout}s timeout]"
        return {"exit_code": p.returncode, "output": _clip(out)}

    def write_file(self, path: str, content: str) -> dict:
        p = subprocess.run(
            ["docker", "exec", "-i", "-w", "/workspace", self.container,
            "bash", "-c", 'mkdir -p "$(dirname "$1")" && cat > "$1"',"_", path,],
            input = content, 
            capture_output=True,
            text=True,
        )
        if p.returncode != 0:
            return {
                "exit_code": p.returncode,
                "output": p.stderr,
            }
        return {
            "exit_code" : 0,
            "output" : f"Wrote {len(content)} chars to {path}",
        }
    
    def read_file(self, path: str) -> dict:
        return self.run(f'cat "{path}"')

    def list_dir(self, path: str) -> dict:
        return self.run(f'ls -la "{path}"')

    def get_patch(self) -> str:
        p = subprocess.run(
            ["docker", "exec", "-w", "/workspace", self.container, "bash", "-c",
             "git add -A && git diff --cached HEAD"],
            capture_output=True, text=True,
        )
        return p.stdout

    def apply_patch(self, patch: str) -> dict:
        w = self.write_file("/tmp/agent.patch", patch)
        if w["exit_code"] != 0:
            return w
        return self.run("git apply --whitespace=nowarn /tmp/agent.patch")
