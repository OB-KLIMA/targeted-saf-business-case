TODO: one line on what this project does.

- Working method and standards: `.claude/rules/`.
- Architecture and code map: `ARCHITECTURE.md`. Workflow and setup: `CONTRIBUTING.md`.
- Dependencies: `uv add <pkg>` (`--group dev|test|docs` if not runtime), never pip.

## Agent skills

- Issue tracker: GitHub Issues, through `gh`; specs and tickets live there. See
  `docs/agents/issue-tracker.md`.
<!-- [mode:production] -->
- Domain docs: `GLOSSARY.md` and `docs/adr/` at the root. See `docs/agents/domain.md`.
<!-- [/mode] -->
<!-- [mode:research] -->
- Domain docs: `GLOSSARY.md` at the root; no ADRs in this repo, so `/domain-modeling`
  records none. See `docs/agents/domain.md`.
<!-- [/mode] -->
- Research notes (`/research`): `docs/research/`.
