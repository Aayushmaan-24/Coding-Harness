import subprocess
import uuid

from backend.sandbox.repo_cache import ensure_cached

DEFAULT_IMAGE = "harness-sandbox:latest"

# Keep Python/Node caches out of git, so they never end up in patches.
EXCLUDES = r"printf '__pycache__/\n*.pyc\n.pytest_cache/\nnode_modules/\n' >> .git/info/exclude"


def create_sandbox(image: str = DEFAULT_IMAGE, repo_url: str | None = None) -> str:
    """Start an isolated container with a git baseline. Returns its name."""
    name = "agent-" + uuid.uuid4().hex[:8]
    cmd = ["docker", "run", "-d", "--name", name,
           "--memory", "512m", "--cpus", "1", "--workdir", "/workspace"]
    if repo_url:
        cache = ensure_cached(repo_url)
        cmd += ["-v", f"{cache}:/cache/repo.git:ro"]
    cmd += [image, "sleep", "infinity"]

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"docker run failed: {result.stderr}")

    if repo_url:
        setup = "git -c safe.directory='*' clone -q /cache/repo.git /workspace && " + EXCLUDES
    else:
        setup = "git init -q && git commit -q --allow-empty -m base && " + EXCLUDES
    r = subprocess.run(["docker", "exec", "-w", "/workspace", name, "bash", "-c", setup],
                       capture_output=True, text=True)
    if r.returncode != 0:
        destroy_sandbox(name)
        raise RuntimeError(f"sandbox setup failed: {r.stderr}")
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