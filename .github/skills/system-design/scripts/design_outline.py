#!/usr/bin/env python3
"""Print the outline of SystemDesign.md and the lines that mark open questions.

    python design_outline.py                  # finds SystemDesign.md at the repo root
    python design_outline.py path/to/file.md

Every line is printed with its line number, so an answer can cite it as
SystemDesign.md:<line>. "Open" lines are ones that say something is still
open, planned, not implemented, or remains to be verified.
"""
import re
import subprocess
import sys
from pathlib import Path

OPEN_WORDS = re.compile(
    r"\b(still open|are open|is open|open question|planned|not implemented|"
    r"remain(s)? to be|not yet|future work|future decisions?|TODO|TBD)\b",
    re.IGNORECASE,
)


def repo_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return Path.cwd()


def outline(lines):
    """[(line_number, level, title)] for every markdown heading outside code blocks."""
    result, in_code = [], False
    for n, line in enumerate(lines, 1):
        if line.startswith("```"):
            in_code = not in_code
        elif not in_code and (m := re.match(r"(#+)\s+(.*)", line)):
            result.append((n, len(m.group(1)), m.group(2).strip()))
    return result


def open_lines(lines):
    """[(line_number, text)] for lines that mark something as open or unverified."""
    return [(n, line.strip()) for n, line in enumerate(lines, 1) if OPEN_WORDS.search(line)]


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else repo_root() / "SystemDesign.md"
    if not path.exists():
        sys.exit(f"{path} not found")
    lines = path.read_text(encoding="utf-8").splitlines()

    print(f"Sections of {path.name}:")
    for n, level, title in outline(lines):
        print(f"  {path.name}:{n:<4} {'  ' * (level - 1)}{title}")

    found = open_lines(lines)
    print(f"\nOpen or unverified ({len(found)}):")
    for n, text in found:
        print(f"  {path.name}:{n:<4} {text}")


if __name__ == "__main__":
    main()
