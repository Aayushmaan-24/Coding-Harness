import subprocess
import uuid

DEFAULT_IMAGE = "python:3.12-slim"

def create_sandbox(image: str = DEFAULT_IMAGE) -> str:
    """ 
    Starts an isolated container that idles until we exec into it. Returns the container name.
    """

    name = f"agent - {uuid.uuid4().hex[:8]}"
    subprocess.run(
        [
            "docker", "run", "-d",
            "--name", name,
            "--memory", "512m",
            "--cpus", "1",
            "--workdir", "/workspace",
            image,
            "sleep", "infinity",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return name

def destroy_sandbox(name: str) -> None:
    subprocess.run(
        [
            "docker", "rm", "-f", name,
        ],
        capture_output=True,
        text=True,
    )
