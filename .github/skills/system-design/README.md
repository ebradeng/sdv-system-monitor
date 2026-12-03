# system-design skill

Keeps [`SystemDesign.md`](../../../SystemDesign.md), the project's intended
system design, in use and up to date. The AI assistant reads it before
changing how components talk to each other, reports when the code and the
design disagree, and records decisions once the team has made them.

## When it is used

- Before a change that crosses a component boundary (Kuksa, Zenoh, the HTTP
  bridge, Cloud Run, Pub/Sub, Splunk).
- When someone asks what the system is *supposed* to do.
- When the code contradicts the design.
- After the team makes a design decision.

## What's in this folder

| Path | What it is |
|---|---|
| `SKILL.md` | The instructions the assistant follows. This is the only file the assistant loads automatically. |
| `README.md` | This file, for people. |
| `scripts/design_outline.py` | Prints the sections of `SystemDesign.md` with line numbers, plus every line that marks something as open or unverified, so answers can cite `SystemDesign.md:52`. |
| `examples/` | Worked examples from this repo: answering a design question (and spotting when the design is silent), reporting the real disagreements between `leda-multi-vehicle/` and the design, and the Databroker decision as a model update. |
| `resources/` | A template for describing a pipeline stage, and a checklist to go through before editing the design file. |

## Using it

The skill lives in `.github/skills/system-design/`, and
`.claude/skills/system-design` is a link to the same folder, so Claude Code
and GitHub Copilot both pick it up.

Run the script from anywhere in the repo:

```
python .github/skills/system-design/scripts/design_outline.py
```
