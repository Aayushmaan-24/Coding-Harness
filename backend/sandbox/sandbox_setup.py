import subprocess
import uuid

DEFAULT_IMAGE = "harness-sandbox:latest"


def create_sandbox(image: str = DEFAULT_IMAGE) -> str:
    """Start an isolated container, init a git baseline, return its name."""
    name = "agent-" + uuid.uuid4().hex[:8]
    result = subprocess.run(
        [
            "docker", "run", "-d",
            "--name", name,
            "--memory", "512m",
            "--cpus", "1",
            "--workdir", "/workspace",
            image,
            "sleep", "infinity",
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"docker run failed: {result.stderr}")

    # Baseline commit so we can diff the agent's changes later.
    subprocess.run(
        ["docker", "exec", "-w", "/workspace", name, "bash", "-c",
         "git init -q && git commit -q --allow-empty -m base"],
        capture_output=True, text=True, check=True,
    )
    return name


def destroy_sandbox(name: str) -> None:
    subprocess.run(["docker", "rm", "-f", name], capture_output=True, text=True)

def cleanup_stale() -> None:
    """Remove leftover agent containers from crashed or killed runs."""
    ids = subprocess.run(
        ["docker", "ps", "-aq", "--filter", "name=agent-"],
        capture_output=True, text=True,
    ).stdout.split()
    if ids:
        subprocess.run(["docker", "rm", "-f", *ids], capture_output=True, text=True)