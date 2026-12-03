---
name: progress-diary
description: Records major project development changes, milestones, and decisions in ProgressDiary.md, and reads it for context from previous work. Use automatically when a major project change is made or a significant development decision is reached, or when previous development context is needed.
---

# Progress diary

`ProgressDiary.md` at the repository root is a historical record of project
development. Read the relevant milestones when earlier decisions or progress
would help with the current task. Check the current code and `SystemDesign.md`
as well: the diary describes what happened, not necessarily what is true now.

## When to update

Automatically update the diary when a major project change is made or a
significant development decision is reached. This includes completing a major
stage, changing the intended architecture or a contract between components, or
making an implementation decision that affects future development. Record a
decision even if implementation has not started, and distinguish it from work
that was actually completed.

Do not create an entry for every prompt, routine question, minor fix, or
unresolved proposal. Record a substantial investigation when its findings or
open questions are important to future work. If a task is interrupted, record
meaningful progress and clearly identify what remains incomplete.

## How to update

Create `ProgressDiary.md` if it does not exist. Keep a table of contents at the
top linking to major milestone or stage headings. Add dated entries under the
relevant heading, creating a milestone and updating the table of contents when
needed. Append to the existing history rather than rewriting or removing it.

For each entry, briefly record what was discussed or decided, what the agent
actually implemented, the important files or project behavior changed, and why
the changes or decisions were made. Include relevant results, limitations, and
open questions when they matter; distinguish planned, completed, and unverified
work. Do not invent missing history or present a proposal as a decision.

For design and implementation decisions, attribute each stated reason to the
human developer, the agent, or both, based on the conversation. Record whether
their reasons agree or conflict, and describe any meaningful difference. If a
reason or agreement has not been stated or confirmed, say it is unknown rather
than assuming it. Agreement with a decision does not necessarily mean agreement
with every reason for it.

Read the relevant sections of `SystemDesign.md` before recording the rationale.
Reference the applicable design or decision when it supports the work. If the
design is silent or conflicts with the work, say so instead of inventing a
justification or silently resolving the conflict. `SystemDesign.md` remains
the source of current intended design; maintain it separately according to the
system-design skill when an actual design decision changes it.

Keep entries concise and useful for future readers. Do not include secrets,
credentials, sensitive personal information, or unnecessary conversation
transcripts.

## Tell the user

Whenever you update the diary, tell the user in your response that
`ProgressDiary.md` was updated. Do not claim an update if it did not happen.
