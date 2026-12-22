# Contributing

Thanks for contributing. This guide covers the setup, the day-to-day workflow
and what a reviewer expects from a pull request.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Git and `make`. uv installs
the right Python version (see `.python-version`) by itself.

```bash
git clone git@github.com:OB-KLIMA/targeted-saf-business-case.git
cd targeted-saf-business-case
make init                     # dependencies, git hooks, .env from .env.example
```

Then fill in the values in `.env`, and check that everything works:

```bash
make check  # pre-commit hooks, security scan, like CI
```

Run `make` alone to list the available recipes.

## Workflow

This is a research project: it has a single branch, `main`, and no releases
nor changelog.

1. Open or pick an issue, and assign it to yourself.
2. Create a branch from `main`.
3. Commit small, focused changes. A commit-msg hook rejects messages that
   don't follow the format in the rules.
4. Run `make check`: CI does not run on its own here.
5. Push and open a pull request **against `main`**. Fill in the template.
6. Address the review comments, then merge once approved. Delete the branch
   after merging.

CI only runs on demand: **Actions > CI > Run workflow**, on any branch.

## Standards

The coding, testing, branch and commit standards are in
[`.claude/rules/`](.claude/rules/): they apply to everyone, not only to
Claude Code. The pre-commit hooks enforce most of them.

Claude Code's permissions are in `.claude/settings.json` (intent in
`.claude/rules/claude-security.md`). Never run it with `--dangerously-skip-permissions`
outside a disposable container.

## Documentation

`make docs` serves the documentation (MkDocs, in `docs/`) on
http://127.0.0.1:8000. The API reference is generated from the docstrings.

## Dependencies

- Add a runtime dependency with `uv add <package>`, a dev-only one with
  `uv add --group dev|test|docs <package>`. Never use pip: it bypasses `uv.lock`.
- Commit `pyproject.toml` and `uv.lock` together.
- Dependabot opens update PRs every month: one for the minor and patch updates
  of each ecosystem, one per major update, never for a release younger than 7
  days. Nothing merges them by itself: check out the branch, run `make check`,
  and merge it by hand.

## Pull requests

A good PR:

- does one thing, and stays small enough to review in under 30 minutes;
- explains *why* in its description, and how to test it;
- updates the docs it affects (`README.md`, `ARCHITECTURE.md`, docstrings);
- passes `make check`.

The **Labeler** workflow labels a pull request or an issue from its title when
it is opened or retitled:

| Title                         | Pull request    | Issue           |
| ----------------------------- | --------------- | --------------- |
| `feat`, `[Feature]`           | `feature`       | `feature`       |
| `fix`, `[Bug]`                | `fix`           | `bug`           |
| `perf`                        | `performance`   | `performance`   |
| `docs`                        | `documentation` | `documentation` |
| a `!`, in addition            | `breaking`      | `breaking`      |
| scope `security`, in addition | `security`      | `security`      |
| scope `deps`                  | `dependencies`  | `dependencies`  |

A title that gives no label leaves those set by hand. An older pull request is
labelled with `.github/scripts/label_by_title.py`.

As a reviewer, answer within one working day. Approve, request changes, or
say when you will look at it.

## Reporting bugs and ideas

Use the issue templates: **Bug report** or **Feature request**.
