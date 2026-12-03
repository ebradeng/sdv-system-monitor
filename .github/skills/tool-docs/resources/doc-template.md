# Template: a saved doc in ToolDocumentation/

Save each doc in the tool's lowercase folder (`leda/`, `zenoh/`, `kuksa/`,
`vss/`, `carla/`, `pubsub/`, `splunk/`) with a name that says what it covers
**and the version**, for example `kuksa/leda-quickstart-0.4.1.md`.
`scripts/search_docs.py` shows the `Version:` line, or the version in the file
name if there is no such line. See `examples/saving-a-doc.md` for a real one.

```markdown
# <What this covers>

**Tool:** <Eclipse Kuksa Databroker>
**Version:** <0.4.1>  (the version the source describes, not today's date)
**Source:** <URL of the page, or "inspected" for something we checked ourselves>
**Saved:** <YYYY-MM-DD>

## Inspection scope (if we checked it ourselves)
<What was inspected and how: image digest, release, commands used.>

## <The part we use>
<Only what this project needs, e.g. a table of signal paths, types and units,
with a note on how it applies here.>
```

Keep it to the pages we actually reach for. Don't mirror a whole docs site.
