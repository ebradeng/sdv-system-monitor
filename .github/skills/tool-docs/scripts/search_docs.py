#!/usr/bin/env python3
"""Search ToolDocumentation/ for a term and show which version each hit describes.

    python search_docs.py "connect/endpoints"
    python search_docs.py databroker --tool kuksa

Prints file:line for every match, plus the "Version:" line from that file's
header (see resources/doc-template.md), so you can tell whether the doc
matches the version we pin. Prints a clear message when nothing is found,
which means: go to the version-specific sources table in SKILL.md.
"""
import argparse
import re
import subprocess
from pathlib import Path


def repo_root():
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (OSError, subprocess.CalledProcessError):
        return Path.cwd()


def doc_version(lines, path=None):
    """The version a saved doc describes: its "Version:" header line, else a
    version number in the file name (e.g. leda-quickstart-0.4.1.md -> 0.4.1)."""
    for line in lines[:15]:
        if m := re.match(r"\s*[*_]*version[*_]*\s*:\s*(.+)", line, re.IGNORECASE):
            return m.group(1).strip(" *_")
    if path is not None and (m := re.search(r"(\d+\.\d+(?:\.\d+)?)", path.stem)):
        return f"{m.group(1)} (from file name)"
    return None


def search(docs, term, tool=None):
    """{path: (version or None, [(line number, text)])} for files containing term."""
    folder = docs / tool if tool else docs
    results = {}
    if not folder.is_dir():
        return results
    needle = term.lower()
    for path in sorted(folder.rglob("*")):
        if not path.is_file() or path.name == "README.md" and path.parent == docs:
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        hits = [(n, line.strip()) for n, line in enumerate(lines, 1) if needle in line.lower()]
        if hits:
            results[path] = (doc_version(lines, path), hits)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("term")
    parser.add_argument("--tool", help="limit to one tool folder: leda, zenoh, kuksa, vss, ...")
    args = parser.parse_args()

    docs = repo_root() / "ToolDocumentation"
    results = search(docs, args.term, args.tool)
    if not results:
        where = f"ToolDocumentation/{args.tool}" if args.tool else "ToolDocumentation"
        print(f"No saved docs mention '{args.term}' in {where}. "
              "Check the version-specific sources table in SKILL.md.")
        return
    for path, (version, hits) in results.items():
        rel = path.relative_to(docs.parent)
        print(f"{rel}  (version: {version or 'not stated - treat with care'})")
        for n, text in hits[:5]:
            print(f"  {rel}:{n}: {text}")
        if len(hits) > 5:
            print(f"  ... {len(hits) - 5} more")


if __name__ == "__main__":
    main()
