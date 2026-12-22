---
name: setup-project
description: Set up a new project from this template, from scratch or from existing code, as a production tool or a research project. Interviews the user first, then adapts the repo. Run once, right after creating the repository from the template.
disable-model-invocation: true
---

# Setup Project

Turn a fresh copy of the template into the user's project: interview them, then apply what
they decided. The interview is the important part: nothing is changed before the user
confirms the recap.

## Ground rules

- **Speak the user's language** in the interview and the summary; write every file in
  English.
- **Never guess.** Look facts up yourself (files, `git`, `gh`); put every decision to the
  user. When something is unclear or unexpected mid-way, stop and ask.
- **The guardrails hold** (`.claude/rules/claude-security.md`): each command that touches
  GitHub or installs a package asks for confirmation; never read `.env` files, including
  in imported code; delete tracked files with `git rm`, never `rm -rf`. You may not edit
  `.pre-commit-config.yaml` or `.claude/settings.json`: tell the user what to change there.
- **This skill is the one exception** to "never push to `dev`/`main`": it bootstraps an
  empty repository, so it commits and pushes straight to the default branch.

## Presentation

The interview and the summary must be pleasant to read: short lines, white space, no wall
of text. Follow the `grilling` discipline (rounds over the frontier of open decisions, a
recommendation for every question, facts looked up rather than asked) with this layout
instead of its own:

```markdown
## 🧭 Round 2/4 · Shape of the code

> One line on what this round settles.

**Q4 · Package name**
Question in one or two lines.

| | Option | Why |
|---|---|---|
| a | … | … |
| b | … | … |

➡️ **Recommended: a**, because …

---

**Q5 · …**

---

Answer `ok` to accept every recommendation, or per question (`Q4: b`).
```

- One idea per question; options as a list or a small table, never a paragraph.
- A question with no sensible default (what the project does) says so instead of a
  recommendation: "➡️ Tell me in two or three sentences."
- At most 5 questions per round. Number questions across rounds (Q1, Q2… never restart).

## 1. Check the starting point

Stop and explain if any of these fails:

- `src/template_repo/` exists: the project has not been set up yet.
- `gh repo view --json nameWithOwner,defaultBranchRef` works and is **not**
  `klima-aero/template-repo` (never run this skill on the template itself).
- `git status --porcelain` is empty, and the only branch is `prod`.

## 2. Interview

Call the Skill tool with `domain-modeling` to settle the domain terms as they come up, but
hold them: list them in the recap, and write `GLOSSARY.md` only after the go (step 5).
Then run the rounds below; skip a question already answered, add one when an answer opens
a new branch.

**Round 1 · The project**

1. What the project does, for whom, its inputs and outputs (open question).
2. **Production tool or research project?** Explain the consequence in a table: production
   gets `dev` → `prod`, the Release workflow and `CHANGELOG.md`, CI on every PR, ADRs and
   test-first work; research gets a single `main` with no branch rules, `make init`, no
   releases nor changelog, CI on demand only, no ADRs, no tests. Recommend from answer 1.
3. From scratch, or from existing code? If existing: a local path or a git URL.

**Round 2 · Shape**

4. **Package name.** Propose 3 functional names and 3 fun ones (a pun, a mascot, a
   reference to the domain), each with its distribution name (`kebab-case`, used for the
   command) and import name (`snake_case`). Check that each is a valid identifier and does
   not shadow a standard-library or common package.
5. How it runs: command line, library, API, batch job, notebooks.
6. Data: sources, volume, what stays out of git (`data/` is for small samples only).
7. Other ecosystems: JS/TS (eslint/prettier hooks, npm in Dependabot), Docker.
8. Authors (propose `git config user.name` / `user.email`).

**Round 3 · Standards and links**

9. Rules to drop: list each file of `.claude/rules/` with its one-line `description`, and
   recommend removing those that don't apply (`python-ml-framework.md` without machine
   learning, `python-async.md` without async I/O…). Never offer to remove
   `claude-security.md`, `working-method.md` or `version-control.md`.
10. The template's sample code: keep `config.py` (settings from `.env`) and the CLI entry
    point, or remove them?
11. Links: the Notion page and the Slack channel, or "later".

**Round 4 · Existing code** (only when there is some)

Look at the source first (for a URL, clone it with `--depth 1` into a new temporary
directory outside the repo; never run anything from it). Then present:

12. The import map: a table `source → destination` (importable code → `src/<pkg>/`, tests →
    `tests/` in production only, notebooks → `notebooks/`, scripts → `scripts/`, small data samples → `data/`),
    and what is left out (`.git`, `.env*`, virtual environments, caches, large data,
    credentials).
13. Dependencies: the runtime and dev dependencies found (`requirements*.txt`, `setup.py`,
    `pyproject.toml`, imports), mapped to `uv add` / `uv add --group …`; tools that ruff
    replaces (black, isort, flake8…) dropped. Flag any that needs a Python older than the
    template's.

**Recap.** End the interview with a recap of every decision in one table, and wait for an
explicit go.

## 3. Apply the mode

The files that differ between the two modes hold both versions, each inside a block
tagged with its mode: `# [mode:production]` … `# [/mode]` in `Makefile`, YAML and TOML,
`<!-- [mode:research] -->` … `<!-- [/mode] -->` in Markdown. Keep the chosen mode's
lines, drop the other mode's blocks, and remove every tag line:

```bash
mode=research   # or production
git grep -l '\[mode:' -- ':!.claude/skills/setup-project' | while read -r f; do
  awk -v keep="$mode" '
    /\[mode:[a-z]+\]/ { drop = ($0 !~ "\\[mode:" keep "\\]"); next }
    /\[\/mode\]/     { drop = 0; next }
    !drop
  ' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
done
git grep -n '\[/\?mode' -- ':!.claude/skills/setup-project'   # must print nothing
```

Then, in **research** mode only:

- `git rm .github/workflows/release.yml CHANGELOG.md`: there are no releases.
- `.github/dependabot.yml`: every `interval: "weekly"` becomes `interval: "monthly"`, and
  every `day: "monday"` line goes, commented-out entries included.
- No tests: `git rm -r tests/ .claude/rules/python-testing.md`, then
  `uv remove --group test hypothesis pytest pytest-cov pytest-timeout`, and in
  `pyproject.toml` drop `"test"` from `default-groups`, the `[tool.pytest.*]` and
  `[tool.coverage.*]` tables, `"tests"` from the mypy `files` and the ruff `src`, the `PT`
  rule and the `"tests/*"` per-file ignores. The mode blocks already took the test job out
  of CI and `make check`. The `tdd` and `implement` skills stay.
- Leave the rest of `.github/workflows/ci.yml` as it is: it starts on its own only for
  `dev`, which a research project doesn't have, and keeps `workflow_dispatch` for runs on
  demand.
- `.claude/settings.json` still asks before `make release`: harmless, and Claude may not
  edit that file.

Then remove the rules the user dropped (`git rm`), and the sample code if asked (with its
tests, and the `[project.scripts]` entry when the CLI goes).

## 4. Rename the package

With `<owner>/<repo>` from `gh repo view`, `<dist>` and `<pkg>` from Q4:

```bash
git mv src/template_repo src/<pkg>
git grep -l -e klima-aero/template-repo -e template-repo -e template_repo \
  | xargs perl -pi -e 's|klima-aero/template-repo|<owner>/<repo>|g;
                     s/template-repo/<dist>/g; s/template_repo/<pkg>/g'
uv lock
```

Check the result with `git diff`.

## 5. Fill in the project-specific parts

- `README.md`: the title, the line under the badges, the Notion and Slack links; delete the
  *Using this template* section.
- `CLAUDE.md`: its first line. `ARCHITECTURE.md`: *Bird's eye view* and *Code map*.
- `pyproject.toml`: `description` and `authors`. `LICENSE`: the current year.
  `src/<pkg>/__init__.py`: its docstring. `.env.example`: the variables the project needs.
- `.github/dependabot.yml`: uncomment the npm, docker or docker-compose entries the project
  uses (Q7).
- `GLOSSARY.md`: the domain terms settled in the interview, in the `domain-modeling` format.

`git grep -n TODO` must come back empty.

## 6. Check, then commit

`make init` (research) or `make init-dev` (production), then `make check`: everything green.
Then `git rm -r .claude/skills/setup-project` (this skill is done with its files), and
commit everything as `chore: set up the project from the template`.

## 7. Import the existing code

Only when there is some. Copy along the import map (Q12), never `.git` or `.env*`, and add
the dependencies (Q13). Then adapt it completely:

1. `uv run ruff check --fix` and `uv run ruff format`, then fix every remaining ruff and
   mypy error by hand. No blanket `# noqa` or `# type: ignore`: a targeted one only where
   the cause lies outside the code (an untyped third-party library), with its reason.
2. Production only: port the existing tests to `tests/`, mirroring `src/<pkg>/`, in the style of
   `.claude/rules/python-testing.md`. A test that fails on the original code is reported
   to the user, never "fixed" by changing what it expects.
3. Production only: write no new tests; list the modules without tests, and offer to open one GitHub issue
   per gap (labelled `ready-for-agent`, see `docs/agents/issue-tracker.md`).
4. Update the *Code map* of `ARCHITECTURE.md` with the imported modules.

`make check` green, then commit as `feat: import the existing code from <source>`.

## 8. GitHub

Show each command before running it.

- **Research**: rename `prod` to `main` (the default branch follows), then align the clone
  and push:
  ```bash
  gh api -X POST repos/<owner>/<repo>/branches/prod/rename -f new_name=main
  git branch -m prod main
  git fetch --prune origin && git branch -u origin/main main && git remote set-head origin -a
  git push origin main
  ```
- **Production**: create `dev` from the setup commits and make it the default branch;
  `prod` stays where the template left it, locally too, until the first release:
  ```bash
  git switch -c dev
  git branch -f prod origin/prod
  git push -u origin dev
  gh repo edit --default-branch dev
  ```

Offer to create the `ready-for-agent` label (`gh label create ready-for-agent`).

## 9. Summary

End with exactly two blocks, short enough to read at a glance:

```markdown
## ✅ <dist> is ready · <Production|Research>

| | |
|---|---|
| Package | `<pkg>` (`uv run <dist>`) |
| Branches | … |
| Code | from scratch / imported from … (N modules, N tests) |
| Checks | `make check` ✅ |
| Commits | `<sha>` chore: set up…, `<sha>` feat: import… |

## 👉 Your turn

- [ ] **Advanced Security** (Settings > Advanced Security): turn on Dependabot alerts,
      Dependabot security updates, secret scanning and push protection.
- [ ] …
```

The *Your turn* list holds only what applies:

- Production: **General**, keep *Allow squash merging* on (the CI automerge squashes
  Dependabot PRs); **Rules > Rulesets**, if the plan offers them: for `dev`, require a pull
  request and the CI checks; for `prod`, block force pushes and deletion. First release,
  when `dev` is ready: `make release BUMP=minor` (0.1.0).
- Research: optionally a ruleset requiring a pull request on `main`.
- Optionally, **Secrets and variables > Actions > Variables**: `RUNNER` = `self-hosted` runs
  the workflows on the organisation's self-hosted runner, at no Actions minutes
  (`gh variable set RUNNER --body self-hosted`; see klima-aero/flightoptima-dev,
  `runner/README.md`). Without it, they run on GitHub's `ubuntu-latest`.
- Fill in `.env` from `.env.example`.
- Create the Notion page and the Slack channel if they were left for later, named after the
  repository; in the channel, `/github subscribe <owner>/<repo>` (GitHub app for Slack).
- Without JS/TS code, the `eslint` and `prettier` hooks in `.pre-commit-config.yaml` only
  ever skip: remove them if you prefer (Claude may not edit that file).
- The coverage gaps of the imported code, with the issues opened for them.
