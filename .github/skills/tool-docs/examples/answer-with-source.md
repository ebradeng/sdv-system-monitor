# Example: answering with the source and the version

> **Question:** Our HTTP bridge opens Zenoh with `mode: "client"` and
> `connect/endpoints` set to `tcp/127.0.0.1:7447`. What does client mode do?

## Steps

1. `python scripts/search_docs.py "client" --tool zenoh`. `ToolDocumentation/`
   has no Zenoh docs yet, so it reports nothing found.
2. `python scripts/pinned_versions.py` shows Zenoh **1.10.1** for both the
   Python package and the router image in the Leda setups.
3. Use the version-specific sources table in `SKILL.md`: Zenoh router 1.10.1
   has a tagged configuration reference and Rust API, and Zenoh Python 1.10.1
   has tagged source and examples. The general manual at zenoh.io is
   unversioned.

## Bad answer

> Client mode makes Zenoh faster.

There's no source and no version, and it isn't what the docs say.

## Good answer

> From the Zenoh deployment guide (https://zenoh.io/docs/getting-started/deployment/):
> in client mode, an application keeps **a single session** with another
> process, typically a Zenoh router (`zenohd`), which connects it to the rest
> of the system. Peer mode instead keeps sessions with many peers. A client
> still runs multicast scouting to find nodes, and `connect.endpoints` lists
> specific nodes to connect to.
>
> For us, that means the bridge connects only to the `zenoh-router` container
> inside the same Leda (`tcp/127.0.0.1:7447`).
>
> **Version:** we run Zenoh 1.10.1, but that guide is unversioned. For
> anything version-sensitive, such as an exact config key, check the tagged
> 1.10.1 configuration reference linked in `SKILL.md`. Note also that the
> separate Windows demo uses Zenoh Python 1.6.2, so the answer may differ
> there.

It names the page, separates what the docs say from how it applies to us, and
states the version gap instead of hiding it.
