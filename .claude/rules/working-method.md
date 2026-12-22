---
description: 'How to work on any task: think first, stay in scope, verify.'
---
# Working Method

Caution over speed; on trivial tasks, use judgment.

## Think before coding
- State your assumptions; if the request is unclear or has several readings, name them and
  ask; don't pick silently.
- If a simpler approach exists, say so; push back when warranted.

## Stay in scope
- Every changed line traces to the request: no extra features, configurability, handling of
  impossible cases, or edits to adjacent code, comments or formatting; don't refactor what
  isn't broken.
- Mention unrelated dead code, don't delete it; remove only what your own change made unused.

## Verify
<!-- [mode:production] -->
- Test first, as the `tdd` skill describes; for a bug, a test that reproduces it. Docs,
  config and CI need no test.
- When a test fails, fix the code: don't edit expected values, loosen tolerances, skip,
  `xfail` or special-case test inputs; if the test is wrong, say why first.
<!-- [/mode] -->
- For a multi-step task, state a short plan with a check per step.
<!-- [mode:production] -->
- Done means `make check` passes (same as CI); faster loop: `make test`, `make lint`.
<!-- [/mode] -->
<!-- [mode:research] -->
- Done means `make check` passes (same as CI); faster loop: `make lint`.
<!-- [/mode] -->

## Sub-agents and tokens
- Spend as few tokens as the task allows; every line of context is paid for again on each
  turn.
- Delegate to a sub-agent the work whose detail you won't need afterwards (a broad search,
  a review, a self-contained implementation), with the model the task needs: Haiku for
  lookups and mechanical edits, Sonnet for routine implementation and review, Opus for
  design, hard debugging and ambiguous specs. Run independent sub-agents in parallel.
- Brief a sub-agent with pointers (paths, line ranges, issue numbers, commits), not pasted
  content, and ask for a short report with a word limit.
- Search before reading (`grep`, `git grep`), read only the lines you need, never re-read
  an unchanged file; prefer quiet output (`-q`, `| tail`) and one targeted command over
  several exploratory ones.
- Invoke a skill only when its task is at hand: no skill for a trivial change or a quick
  answer.
