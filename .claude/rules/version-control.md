---
description: 'Branches, commits, versions and docs.'
---
# Version Control

- Conventional Commits (a hook checks the format): imperative, lowercase description, no
  final period, first line under 72 chars; body says *why*; footer `Closes #42`; one logical
  change per commit.
- Types beyond `feat`/`fix`: `build` for `pyproject.toml` and `uv.lock`, `ci` for
  `.github/workflows/`, `docs` for documentation, `chore` for the rest outside `src/` and
  `tests/`.
- Update the docs a change affects: `README.md`, `docs/` (MkDocs), docstrings, and
  `ARCHITECTURE.md` when a top-level module is added, moved or removed.
- Keep every doc tight (README, ARCHITECTURE, CONTRIBUTING, `docs/`, docstrings):
  only what the reader needs, no filler or restating the code.
