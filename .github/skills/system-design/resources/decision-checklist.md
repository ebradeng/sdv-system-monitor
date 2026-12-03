# Checklist: before editing SystemDesign.md

- [ ] **Has the decision actually been made?** Something still being discussed
      stays out of the file, or goes in marked as open.
- [ ] **Is it in the right stage's section?** Put it where someone working on
      that stage will look, not in a new section at the end.
- [ ] **Does it replace the old text?** Remove what it supersedes; git keeps
      the history.
- [ ] **Does it say why?** One sentence on the reason or constraint behind it.
- [ ] **Are the contracts written down?** Key names, field names, types, units,
      and how the next stage reads them.
- [ ] **Do the other stages still match?** If a message shape changed, check
      the stages that read it (bridge, Cloud Run, Splunk).
- [ ] **Are open questions still marked as open?** Don't remove "still open"
      unless this decision closes it.
- [ ] **Is it still short?** If the file grows past what people will read
      before a change, trim it.
- [ ] **No secrets.** No API keys, tokens or real credentials; say where they
      are supplied at runtime instead.
