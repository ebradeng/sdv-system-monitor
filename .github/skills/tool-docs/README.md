# tool-docs skill

Helps the AI assistant answer questions about the third-party tools this
project builds on (Eclipse Leda, Zenoh, Kuksa, COVESA VSS, CARLA, eCAL, Docker,
Google Cloud Pub/Sub and Splunk) from real, version-specific documentation,
checked against the versions we actually run, and with the source cited. It isn't for this repo's
own Python code, which the assistant reads directly.

## When it is used

- A question about what one of these tools does, what a config option or port
  means, what a VSS signal path is, or why a tool behaves a certain way.
- When saving documentation into `ToolDocumentation/`.

## What's in this folder

| Path | What it is |
|---|---|
| `SKILL.md` | The instructions the assistant follows, including the version-specific documentation table. This is the only file the assistant loads automatically. |
| `README.md` | This file, for people. |
| `scripts/pinned_versions.py` | Lists the tool versions the repo pins (requirements, Compose files, bootstrap scripts), each with file and line. |
| `scripts/search_docs.py` | Searches `ToolDocumentation/` for a term and shows the version each matching doc describes. |
| `examples/` | Worked examples from this repo: answering with source and version, the three Kuksa Databroker versions in use, saying "not found", and what makes the saved Kuksa inspection trustworthy. |
| `resources/doc-template.md` | The template for a new doc in `ToolDocumentation/`. |

## Using it

The skill lives in `.github/skills/tool-docs/`, and `.claude/skills/tool-docs`
is a link to the same folder, so Claude Code and GitHub Copilot both pick it up.

```
python .github/skills/tool-docs/scripts/pinned_versions.py
python .github/skills/tool-docs/scripts/search_docs.py "connect/endpoints" --tool zenoh
```
