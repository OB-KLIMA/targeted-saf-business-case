# Template Repo

<!-- [mode:production] -->
[![CI](https://github.com/klima-aero/template-repo/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/klima-aero/template-repo/actions/workflows/ci.yml)
<!-- [/mode] -->
[![Python 3.15](https://img.shields.io/badge/python-3.15-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

TODO: replace the title and this line with what the project does, and for whom.

- **Notion**: TODO: link to the project's Notion page
- **Slack**: TODO: `#my-project`

## Using this template

> **Template only:** `/setup-project` deletes this section.

1. On GitHub, **Use this template > Create a new repository**. It starts with
   the single branch `prod`.
2. Clone it and, inside, start Claude Code (`claude`) and run `/setup-project`.
   Requirements: [uv](https://docs.astral.sh/uv/), Git, `make` and the GitHub
   CLI `gh`, logged in.

`/setup-project` interviews you about the project, then sets it up from
scratch or from existing code, in one of two modes:

| Mode           | For                                | Branches       | Releases                     |
| -------------- | ---------------------------------- | -------------- | ---------------------------- |
| **Production** | a tool meant to run in production  | `dev` → `prod` | Release workflow, SemVer     |
| **Research**   | research or analysis               | `main`         | none; CI runs only on demand |

It renames the package, fills in the `TODO`s, imports and adapts the existing
code, runs `make check`, sets up the branches on GitHub, and ends with the
steps only you can do (GitHub settings, Notion, Slack).
