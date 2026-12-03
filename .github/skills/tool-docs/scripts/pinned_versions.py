#!/usr/bin/env python3
"""List the tool versions this repo pins, with the file and line each comes from.

    python pinned_versions.py

Use it before trusting a doc page: compare the version the docs describe with
the one printed here. Looks at requirements.txt, Compose files and shell
scripts; anything without a version tag is reported as "unpinned".
"""
import re
import subprocess
import sys
from pathlib import Path

# (tool, regex) - the first group is the version, or empty if unpinned.
PATTERNS = [
    ("Eclipse Zenoh (Python)", re.compile(r"eclipse-zenoh==([\w.]+)")),
    ("Eclipse Zenoh (router image)", re.compile(r"eclipse/zenoh:([\w.]+)")),
    ("Eclipse Kuksa client (Python)", re.compile(r"kuksa-client==([\w.]+)")),
    ("Eclipse Kuksa databroker (image)", re.compile(r"kuksa[-.\w/]*databroker:([\w.]+)")),
    ("Eclipse Leda quickstart (image)", re.compile(r"leda-quickstart-x86(?::([\w.]+))?\s*$")),
]
FILES = ("requirements*.txt", "compose*.yaml", "compose*.yml", "docker-compose*.yml", "*.sh")


def repo_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return Path.cwd()


def scan(root):
    """[(tool, version or '', relative path, line number)]."""
    found = []
    for pattern in FILES:
        for path in sorted(root.rglob(pattern)):
            if any(part.startswith(".") for part in path.relative_to(root).parts[:-1]):
                continue  # skip .venv, .git and similar
            for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                code = line.split("#", 1)[0]
                for tool, regex in PATTERNS:
                    if m := regex.search(code):
                        found.append((tool, m.group(1) or "", path.relative_to(root), n))
    return found


def main():
    root = Path(sys.argv[1]) if len(sys.argv) > 1 else repo_root()
    found = scan(root)
    if not found:
        sys.exit("No pinned tool versions found")
    width = max(len(t) for t, *_ in found)
    for tool, version, path, n in sorted(found, key=lambda f: (f[0], str(f[2]), f[3])):
        print(f"{tool:<{width}}  {version or 'unpinned (latest)':<18} {path}:{n}")
    print("\nNot pinned in the repo: the Kuksa databroker that ships in the Leda image is 0.4.1\n"
          "(see ToolDocumentation/kuksa/leda-quickstart-0.4.1.md). Setups whose bootstrap does\n"
          "not swap it (leda-quickstart, leda-multi-vehicle) run that 0.4.1 broker. Check a\n"
          "running vehicle with: kanto-cm list")


if __name__ == "__main__":
    main()
