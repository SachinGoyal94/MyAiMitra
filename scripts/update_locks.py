"""Regenerate every requirements.txt lock from its requirements.in (versions: constraints.in).

Needs uv (https://docs.astral.sh/uv/). Run from anywhere:

    python scripts/update_locks.py            # all locks
    python scripts/update_locks.py Chatbot    # only the services whose path contains "Chatbot"

Each lock resolves for Linux and Windows and for the Python versions allowed in
pyproject.toml, so the same file serves the Azure app service and the HF Spaces.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCKS = [
    "Backend/Chatbot",
    "Backend/Persona_Flow/backend",
    "Backend/DB_Chat",
    "Backend/Summarizer/backend",
    "Backend/course_gen/backend",
    "Backend/flowchart_maker/mycode",
    "Backend/Image_Generator",
    ".",  # the whole repository for development
]
# The Python versions come from requires-python in pyproject.toml (3.12 and 3.13).


def lock(folder: Path) -> int:
    result = subprocess.run(
        [
            "uv",
            "pip",
            "compile",
            "--universal",  # one file for every operating system and processor
            "--custom-compile-command",
            "python scripts/update_locks.py",
            "--no-strip-extras",
            str(folder / "requirements.in"),
            "-o",
            str(folder / "requirements.txt"),
        ],
        cwd=folder,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        print(f"FAILED  {folder / 'requirements.txt'}\n{result.stderr.strip()}", file=sys.stderr)
    else:
        lines = result.stdout.count("==")
        print(f"ok      {folder / 'requirements.txt'}  ({lines} packages)")
    return result.returncode


def main() -> int:
    wanted = [arg.lower() for arg in sys.argv[1:]]
    failures = 0
    for relative in LOCKS:
        folder = (ROOT / relative).resolve()
        if wanted and not any(word in relative.lower() or word in folder.name.lower() for word in wanted):
            continue
        failures += lock(folder)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
