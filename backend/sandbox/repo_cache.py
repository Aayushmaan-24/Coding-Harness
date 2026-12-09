import hashlib
import subprocess
import threading
from pathlib import Path

CACHE_DIR = Path.home() / ".harness-cache" / "repos"
_lock = threading.Lock()


def ensure_cached(repo_url: str) -> Path:
    """Return the path of an up-to-date bare mirror of the repo, creating it if needed."""
    if not repo_url.startswith("https://github.com/"):
        raise ValueError("Only https://github.com/... URLs are supported")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = CACHE_DIR / (hashlib.sha1(repo_url.encode()).hexdigest()[:12] + ".git")
    with _lock:  # two runs on the same new repo must not clone at the same time
        if path.exists():
            subprocess.run(["git", "-C", str(path), "remote", "update", "--prune"],
                           check=True, capture_output=True, text=True)
        else:
            subprocess.run(["git", "clone", "--mirror", repo_url, str(path)],
                           check=True, capture_output=True, text=True)
    return path