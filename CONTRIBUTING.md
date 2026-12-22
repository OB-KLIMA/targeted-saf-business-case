# Contributing

Thanks for contributing. This guide covers the setup, the day-to-day workflow
and what a reviewer expects from a pull request.

## Setup

Requirements: [uv](https://docs.astral.sh/uv/), Git and `make`. uv installs
the right Python version (see `.python-version`) by itself.

<!-- [mode:production] -->
```bash
git clone git@github.com:klima-aero/template-repo.git
cd template-repo
make init-dev                 # dependencies, git hooks, .env from .env.example
```
<!-- [/mode] -->
<!-- [mode:research] -->
```bash
git clone git@github.com:klima-aero/template-repo.git
cd template-repo
make init                     # dependencies, git hooks, .env from .env.example
```
<!-- [/mode] -->

Then fill in the values in `.env`, and check that everything works:

```bash
uv run template-repo          # runs the command-line entry point
<!-- [mode:production] -->
make check                    # pre-commit hooks, tests, security scan, like CI
<!-- [/mode] -->
<!-- [mode:research] -->
make check                    # pre-commit hooks, security scan, like CI
<!-- [/mode] -->
```

<!-- [mode:production] -->
Run `make` alone to list the available recipes. On a production machine, use
`make init-prod` instead: it installs the runtime dependencies only, exactly
as pinned in `uv.lock`.
<!-- [/mode] -->
<!-- [mode:research] -->
Run `make` alone to list the available recipes.
<!-- [/mode] -->

<!-- [mode:production] -->
## Branches

| Branch | Role                                                            |
| ------ | --------------------------------------------------------------- |
| `dev`  | Default branch. Every change starts from it and comes back to it through a pull request. |
| `prod` | What runs in production. Always **behind or equal to** `dev`, never ahead. |

```
feat/x, fix/y ──PR──▶ dev ──release workflow (fast-forward)──▶ prod
```

- Branch from `dev`, open the pull request against `dev`.
- Never commit, merge, push or open a work branch on `prod`: only the release
  workflow moves it (see [Releases](#releases)). The files are the same on both
  branches.
- Hotfix: branch from `dev`, merge into `dev`, then release.

## Workflow

1. Open or pick an issue, and assign it to yourself.
2. Create a branch from `dev`.
3. Commit small, focused changes. A commit-msg hook rejects messages that
   don't follow the format in the rules.
4. Push and open a pull request **against `dev`**. Fill in the template.
5. Address the review comments, then merge once approved and CI is green.
   Delete the branch after merging.

Never push directly to `dev`, and never change `prod` other than with the
release workflow.

## Releases

A release is a run of the **Release** workflow on `dev` (`make release BUMP=minor`,
or Actions > Release > Run workflow), choosing which part of the version to increment:
`patch`, `minor` or `major` (SemVer). It:

1. runs CI on `dev`;
2. increments the version (`uv version --bump`), turns the `[Unreleased]`
   section of `CHANGELOG.md` into `[X.Y.Z] - YYYY-MM-DD` under a new empty one,
   updates the comparison links at the bottom, and commits both files as
   `chore(release): vX.Y.Z`; it stops if `[Unreleased]` is empty;
3. pushes, in one atomic push, that commit to `dev`, the same commit to `prod`
   (a fast-forward, never forced) and the tag `vX.Y.Z`;
4. creates the GitHub Release as a **draft**, with that section as its notes.

Then, on GitHub (Releases > the draft), check it and **Publish release**. Until
then, the tag and `prod` are already there; only the release page waits.

`CHANGELOG.md` follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/)
and is written along the way: a pull request that changes something for the
project's users adds one line under `## [Unreleased]`, in the `###` section
of its kind, created if missing, in this order:

| Section      | For                                 |
| ------------ | ----------------------------------- |
| `Added`      | new features                        |
| `Changed`    | changes in existing functionality   |
| `Deprecated` | soon-to-be removed features         |
| `Removed`    | now removed features                |
| `Fixed`      | bug fixes                           |
| `Security`   | vulnerabilities                     |

The line says what changed for the user, then the pull request:
`- Export the results to CSV (#42)`; a breaking change starts with
`**Breaking:**`. CI, tests, refactoring and dependency updates get no line.
The released sections and the links at the bottom are the workflow's.

Nobody edits the version by hand. The first release of a project created from
this template is 0.1.0.

A commit pushed or a pull request merged with the workflow's `GITHUB_TOKEN`
starts no other workflow: CI does not run on `dev` after the release commit,
nor after the automerge of a Dependabot pull request (see [Dependencies](#dependencies)).

Everything merged into `dev` goes out together: don't merge into `dev` what is
not ready to ship.
<!-- [/mode] -->
<!-- [mode:research] -->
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
<!-- [/mode] -->

## Standards

The coding, testing, branch and commit standards are in
[`.claude/rules/`](.claude/rules/): they apply to everyone, not only to
Claude Code. The pre-commit hooks enforce most of them.

Claude Code's permissions are in `.claude/settings.json` (intent in
`.claude/rules/claude-security.md`). Never run it with `--dangerously-skip-permissions`
outside a disposable container.

<!-- [mode:production] -->
## Tests

- Mirror the layout of `src/template_repo/` in `tests/`.
- A bug fix comes with a test that fails without the fix.
- Run a single test with `uv run pytest tests/unit/test_x.py::test_name`.

<!-- [/mode] -->
## Documentation

`make docs` serves the documentation (MkDocs, in `docs/`) on
http://127.0.0.1:8000. The API reference is generated from the docstrings.

## Dependencies

- Add a runtime dependency with `uv add <package>`, a dev-only one with
  `uv add --group dev|test|docs <package>`. Never use pip: it bypasses `uv.lock`.
- Commit `pyproject.toml` and `uv.lock` together.
<!-- [mode:production] -->
- Dependabot opens update PRs every week (Monday): one for the minor and patch
  updates of each ecosystem, one per major update, never for a release younger
  than 7 days. CI merges the minor and patch PR by itself (squash) once every check
  is green; a major update waits for a review like any other PR.
<!-- [/mode] -->
<!-- [mode:research] -->
- Dependabot opens update PRs every month: one for the minor and patch updates
  of each ecosystem, one per major update, never for a release younger than 7
  days. Nothing merges them by itself: check out the branch, run `make check`,
  and merge it by hand.
<!-- [/mode] -->

## Pull requests

A good PR:

- does one thing, and stays small enough to review in under 30 minutes;
- explains *why* in its description, and how to test it;
<!-- [mode:production] -->
- adds its line to `CHANGELOG.md` if it changes something for the users
  (see [Releases](#releases));
<!-- [/mode] -->
- updates the docs it affects (`README.md`, `ARCHITECTURE.md`, docstrings);
<!-- [mode:production] -->
- passes CI.
<!-- [/mode] -->
<!-- [mode:research] -->
- passes `make check`.
<!-- [/mode] -->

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
