---
name: tool-docs
description: Looks up how the third-party tools in this project work, including Leda, Zenoh, Kuksa, VSS, CARLA, eCAL, Docker, Google Cloud Pub/Sub and Splunk. Use for questions about these tools, their configuration or behavior, and when adding documentation to ToolDocumentation/. Not for questions about this repo's own Python code, which should be read directly.
---

# Tool documentation lookup

Questions about the tools we build on are easy to answer badly. The tools move
fast, versions differ, and an answer that is right for Zenoh 1.x may be wrong
for the version we pin. So the point of this skill is to answer from something
real and say where it came from, rather than from memory.

## Where to look, in order

**1. `ToolDocumentation/`** - documentation we have saved into the repo.
One folder per tool, lowercase: `leda/`, `zenoh/`, `kuksa/`, `vss/`.
Search it first and check the documented version against the version being
used. It works offline, but a saved document may describe another deployment.

`python .github/skills/tool-docs/scripts/search_docs.py "<term>" [--tool kuksa]`
lists matching lines and the version each saved doc describes.

The folder may be empty or only partly filled. That is expected, not an error.

**2. Official version-specific sources** - when the local folder does not
answer the question. Check `SystemDesign.md` for the deployment's current
versions; the Windows demo uses a different Zenoh version.

| Tool and version | Documentation or reference |
|---|---|
| Leda `test-0.1.0-M3-rc` | [M3 release](https://github.com/eclipse-leda/leda-distro/releases/tag/v0.1.0-M3) and [M3 source](https://github.com/eclipse-leda/leda-distro/tree/v0.1.0-M3). These describe the related M3 milestone, not a verified exact match for the inspected release-candidate image. |
| Zenoh router 1.10.1 | [Tagged configuration reference](https://github.com/eclipse-zenoh/zenoh/blob/1.10.1/DEFAULT_CONFIG.json5) and [1.10.1 Rust API](https://docs.rs/zenoh/1.10.1/zenoh/). The [general manual](https://zenoh.io/docs/) is unversioned. |
| Zenoh Python 1.10.1 | [Tagged Python source and examples](https://github.com/eclipse-zenoh/zenoh-python/tree/1.10.1). |
| Zenoh Python 1.6.2 | [Tagged Python source and examples](https://github.com/eclipse-zenoh/zenoh-python/tree/1.6.2) for the separate Windows demo. |
| Kuksa Databroker 0.4.1 | [Archived 0.4.1 documentation](https://github.com/eclipse-archived/kuksa.val/tree/0.4.1/doc/KUKSA.val_data_broker). |
| Kuksa Python client 0.6.0 | [Tagged SDK documentation](https://github.com/eclipse-kuksa/kuksa-python-sdk/tree/0.6.0/docs). The client and Databroker versions are distinct. |
| VSS 4.0 | [Tagged VSS 4.0 catalog](https://github.com/COVESA/vehicle_signal_specification/tree/v4.0/spec). The [general VSS manual](https://covesa.github.io/vehicle_signal_specification/) is unversioned. |
| CARLA 0.9.16 | [CARLA 0.9.16 documentation](https://carla.readthedocs.io/en/0.9.16/). |
| eCAL 6.1.1 | [Tagged documentation source](https://github.com/eclipse-ecal/ecal/tree/v6.1.1/doc/rst). |
| Docker Engine 29.9.3 | [Engine 29 release notes](https://docs.docker.com/engine/release-notes/29/#2993); select the 29.9.3 section. |
| Docker Compose 5.7.1 | [Compose 5.7.1 release notes](https://github.com/docker/compose/releases/tag/v5.7.1). |
| Docker Desktop 4.100.1 | [Desktop release notes](https://docs.docker.com/desktop/release-notes/); select the 4.100.1 section. |
| Google Cloud Pub/Sub | [Product documentation](https://cloud.google.com/pubsub/docs); service documentation is not pinned in this project. |
| Splunk | [HTTP Event Collector documentation for 10.4](https://help.splunk.com/en/splunk-enterprise/get-started/get-data-in/10.4/get-data-with-http-event-collector/format-events-for-http-event-collector); the installed Splunk version is not recorded, so verify it before relying on this version. Direct retrieval returned HTTP 403 during link checking. |

When a version changes, verify and update the corresponding reference. Prefer
tagged sources over rolling manuals for version-sensitive details. If only a
different version or an unversioned manual is available, say so rather than
assuming it applies. `python .github/skills/tool-docs/scripts/pinned_versions.py`
lists every version pinned in the repo with its file and line; this project
runs three Kuksa Databroker versions (`examples/version-mismatch.md`).

## Say where the answer came from

Cite the local path (`ToolDocumentation/zenoh/config.md`) or the URL. Someone
reading the answer needs to know whether to trust it for our version, and they
cannot judge that without the source.

If neither source answers the question, say so. A guess about a port number or
a config key is worse than "I could not find this" because it looks just as
confident and sends someone debugging in the wrong direction.
`examples/answer-with-source.md` and `examples/not-found.md` show both cases.

## This repo's own code is not in scope

The READMEs in `leda/`, `leda-quickstart/`, `leda-multi-vehicle/` and
`V2-leda-carla-bridge/` already document our pipelines - the signals, the
ports, the setup steps, the payload format. For questions about how *our* code works, read
that and the source directly. Use this skill for the tools underneath it.

## Adding documentation to the folder

When saving a doc: put it in the tool's lowercase folder, give it a name that
says what it covers, and note the version it describes and where it came from.
A saved doc with no version is hard to trust later, because nobody can tell
whether it has gone stale. Put the version in the file name as well, and start
from `resources/doc-template.md`; `ToolDocumentation/kuksa/leda-quickstart-0.4.1.md`
is a good model (`examples/saving-a-doc.md`).

Prefer the pages we actually reach for over a full mirror of a docs site. A
small folder people trust beats a large one they have to wade through.

## Supporting files

| Path | Use it for |
|---|---|
| `scripts/pinned_versions.py` | Every tool version pinned in the repo, with file and line |
| `scripts/search_docs.py` | Searching `ToolDocumentation/`, with each doc's version |
| `examples/answer-with-source.md` | An answer that cites the source and states the version |
| `examples/version-mismatch.md` | The three Kuksa Databroker versions in this project |
| `examples/not-found.md` | Saying "I couldn't find this" instead of guessing |
| `examples/saving-a-doc.md` | What makes the saved Kuksa inspection worth trusting |
| `resources/doc-template.md` | Starting a new doc in `ToolDocumentation/` |
