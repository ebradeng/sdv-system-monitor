# Example: saying "I couldn't find this"

> **Question:** Which Splunk version are we on, and what index and HEC token
> does the dashboard use?

## What the search finds

- `python scripts/search_docs.py splunk` finds no saved Splunk docs.
- The version table in `SKILL.md` says the installed Splunk version **is not
  recorded**, and links the HEC documentation for 10.4 with a warning to
  verify the version first.
- `SystemDesign.md:223-228` says the cloud-side changes for the
  individual-signal contract "remain to be coordinated".
- `bridges/pubsub_to_splunk.py` sends events to index `sdv`, but the token is
  typed in at runtime and is not in the repo, as it should be.

## Bad answer

> It's Splunk 10.4 with the `main` index and the default HEC token.

Every part of that is a guess that looks just as confident as a real answer,
and tokens are secrets that shouldn't be guessed at or written into chat.

## Good answer

> I couldn't find the Splunk version: it isn't recorded in the repo or in
> `SKILL.md`, so the 10.4 HEC docs linked there may not match. The forwarder
> (`bridges/pubsub_to_splunk.py`) sends to index `sdv`. The HEC token is
> entered at runtime and isn't stored anywhere in the repo, which is
> correct. The person who runs the Splunk instance can confirm the version.
> Once known, it belongs in the Tool versions table in `SystemDesign.md`.
