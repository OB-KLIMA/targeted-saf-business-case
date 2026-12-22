---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
license: MIT (c) 2026 Matt Pocock, from github.com/mattpocock/skills@5863806
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

If the user passes a ticket reference, read the GitHub issue (`gh issue view <number> --json number,title,body,labels,comments`) and state its title before starting. If the reference is ambiguous, ask.

You orchestrate; an **implementer sub-agent** writes the code, so the edit-and-test churn stays out of your context:

1. Agree the seams under test with the user, as the `tdd` skill describes: the sub-agent can't ask them. Record the starting commit (`git rev-parse HEAD`): it is the fixed point of every review below.
2. Spawn the implementer with a fresh context window, on Sonnet (Opus when the work needs real design judgement). Brief it with pointers, not pasted content: the issue number or spec path, the agreed seams, the files to start from. It calls the Skill tool with "tdd" at those seams, runs typechecking and single test files regularly, the full test suite once at the end, commits its work to the current branch, and reports in under 200 words what it changed and what it left open.
3. Call the Skill tool with "code-review", with the starting commit as the fixed point. If it reports blockers, send them to the implementer (same sub-agent, or a fresh one with the review as its brief), which commits its fixes, then review again. Stop after **3 reviews** at most, to keep the token cost bounded: report the blockers still open to the user instead of looping.
