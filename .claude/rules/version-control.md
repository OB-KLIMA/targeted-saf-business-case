---
description: 'Branches, commits, versions and docs.'
---
# Version Control

<!-- [mode:production] -->
- Branch from `dev` (`feat/…`, `fix/…`, `docs/…`) and open a PR against `dev`; never push to
  `dev` or `prod`: `prod` moves only through the Release workflow, which fast-forwards it to
  `dev`. The files are the same on both branches.
<!-- [/mode] -->
- Conventional Commits (a hook checks the format): imperative, lowercase description, no
  final period, first line under 72 chars; body says *why*; footer `Closes #42`; one logical
  change per commit.
- Types beyond `feat`/`fix`: `build` for `pyproject.toml` and `uv.lock`, `ci` for
  `.github/workflows/`, `docs` for documentation, `chore` for the rest outside `src/` and
  `tests/`.
<!-- [mode:production] -->
- Versions follow SemVer and are set only by the Release workflow (`uv version --bump`):
  never edit the version by hand.
- A user-facing change adds its line to `CHANGELOG.md` under `[Unreleased]`, ending with
  `(#<PR>)`, `**Breaking:**` first if so. The rest of the file is the Release workflow's.
<!-- [/mode] -->
- Update the docs a change affects: `README.md`, `docs/` (MkDocs), docstrings, and
  `ARCHITECTURE.md` when a top-level module is added, moved or removed.
- Keep every doc tight (README, ARCHITECTURE, CONTRIBUTING, `docs/`, docstrings):
  only what the reader needs, no filler or restating the code.
