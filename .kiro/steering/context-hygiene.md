---
inclusion: always
---

# Context hygiene

- Retrieval is most of the token cost. Search first, read targeted line ranges, and do not re-read files already in context.
- Keep durable state in files, not only in the chat: plan, decisions and findings go in `docs/notes/current-state.md`. Re-read it after a restart or compaction.
- Write large outputs (long logs, wide result sets) to `docs/notes/<topic>.md` as aggregates or masked samples, then cite the path. Never store row-level personal data.
- Delegate exploration to a read-only agent with a one-sentence goal and exact identifiers. Ask for a summary of at most 15 lines with sources.
- Check `docs/notes/current-state.md` for the same subgoal before starting a sub-agent. Do not start duplicates.
- Do not switch models mid-session for small tasks. Hand-offs reprocess context and can cost more than they save.
- Steering is "keep in memory", skills are "do this now". Put new pitfalls in the matching `*-gotchas.md`, not in this file.
- Keep always-on steering short. Put detail in `fileMatch`, `auto` or `manual` steering, or in a skill.
