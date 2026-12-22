# Domain Docs

How the skills consume this repo's domain documentation.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root: the domain vocabulary.
<!-- [mode:production] -->
- **`docs/adr/`**: the ADRs that touch the area you're about to work in.
<!-- [/mode] -->

If one doesn't exist, **proceed silently**: don't flag its absence or suggest creating it upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and `/improve-codebase-architecture`) creates it lazily, when terms or decisions actually get resolved.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

<!-- [mode:production] -->
## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts ADR-0007 (event-sourced orders), but worth reopening because…_
<!-- [/mode] -->
