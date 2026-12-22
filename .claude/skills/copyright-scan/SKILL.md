---
name: copyright-scan
description: "Scan source code for potential copyright and licence issues, including code an AI reproduced from existing projects without crediting the source. Combines ScanCode (notices and licence text), git history signals and Opus reviewers that look for code which probably came from somewhere else, all without sending any code or fingerprint out. Use when the user asks to check code for copyrighted, copied, plagiarised or unattributed code, or for licence compliance of their own source, including the licences of the datasets it reads."
---

Finds code in the scan target (default `src/`; the user may pass other paths) that may be copied from somewhere else, and reports each case with its evidence. It also finds the datasets the code reads and checks their licences against what the project does with them. The result is a risk triage, not legal advice: say so in the report.

**Nothing leaves the machine.** No code, fingerprint, hash or file path is sent to any service: no SCANOSS, no code search engine, no web lookup, not even to open a dataset's licence page. The only network use is downloading ScanCode itself on the first run.

No method catches everything. Each layer covers a gap in the others:

| Layer | Catches | Misses |
|---|---|---|
| ScanCode | Copyright notices, licence text, SPDX tags, author lines | Copies with no notice |
| Git history | Large one-shot additions, a sudden change of style | Nothing on its own; it ranks files for review |
| Opus review | Code it recognises from well-known projects, copied comments, style breaks, known constants | Code it has never seen |
| Dataset licences | Datasets read under terms the project's use breaks (non-commercial, no redistribution, NDA, missing attribution) | Datasets the docs don't list; terms changed since the docs were written |

Without snippet matching against an open-source index, a near-exact copy with no notice is caught only if Opus recognises it: say so in the report.

## 1. Set up

1. Resolve the target paths and list the source files: `git ls-files <paths>`, so ignored and generated files stay out. Stop if the list is empty.
2. Find the project's own licence (`LICENSE`, the `license` field of `pyproject.toml`); if there is none, say so in the report, since every copied licence then has to be judged on its own.
3. Find the dataset documentation: the `piaf-datalake` checkout next to the repo (`../piaf-datalake`), or the path the user gives. It holds one page per source in `docs/sources/<name>.md`, with a `- **Licence**:` line and sometimes licence notes further down, the list of sources in `docs/sources/index.md`, a summary in `THIRD_PARTY_NOTICES.md`, and sources examined but not used in `docs/source-survey.md`. If it is missing, run the other layers and say in the report that the dataset layer is missing.
4. Make an output directory: `OUT=$(mktemp -d)`. Every tool writes there, never into the repo.

## 2. Run the local scans

Run them in the foreground, in parallel where possible. ScanCode runs through `uvx`, so it never enters the project's dependencies, and needs an older Python than the project.

- **ScanCode**:
  `uvx --python 3.12 --from scancode-toolkit scancode -clpi --strip-root --json-pp "$OUT/scancode.json" <paths>`
  Keep every file with a copyright statement, holder, author or licence detection that is not the project's own (compare with `LICENSE` and the `pyproject.toml` authors).
- **Git history**: `git log --numstat --format='%h %ad %s' --date=short -- <paths>`. Flag commits that add more than about 150 lines to one file at once, and files whose style (naming, docstring format, comment language, typing) differs from the rest of the repo.

- **Datasets**: find every dataset the target reads, in code, configs and notebooks (`git ls-files`, not only the scan paths):
  - `piaf_datalake.client` calls with a name: `open_run`, `open_static`, `runs`, `where` (dataset names), `obs` (observation sources), `traffic` (traffic sources);
  - any dataset or source name from `docs/sources/index.md` in a string, config or path;
  - direct reads: buckets (`s3://`, `gs://`), URLs and hosts matched against the Base URL column and the **Fate** line of the source pages; paths under `/mnt/klima/` (look for a README or provider name next to the data).
  For each, record where it is read (`file:line`) and its licence from the source page, else `THIRD_PARTY_NOTICES.md` or `docs/source-survey.md`, else `unknown`; a page that says "unverified" counts as unknown. Then look at what the project does with the data and its products (model weights, scores, images, a served dashboard or API, files shipped in the repo or a package), whether it is commercial, and where it credits sources (README, `THIRD_PARTY_NOTICES.md`, UI, docs).

If a tool fails to install or run, report the error, carry on with the other layers and say in the report which layer is missing. Don't work around a denied command.

## 3. Review with Opus

Split the files into batches of about 8, longest and most-flagged first, and at most 6 batches; if more files remain, prioritise flagged files and list the unreviewed ones in the report. Spawn one Opus sub-agent per batch, all in parallel, each with a fresh context. Brief each with the file paths, the scanner hits for those files (`file:lines → notice or licence`) and this task:

> Read each file in full. Work offline: no web search, web fetch, `gh` or other network command. For every block that may be copied from existing code, report `file:start-end`, a confidence (high/medium/low), the evidence and the likely source (project, file, licence) if you know it. Look for:
> - code you recognise from a known project or a widely copied snippet (Stack Overflow, popular libraries, textbooks, RFC reference code);
> - comments, docstrings or error messages that read as if lifted from elsewhere: another project's name, paths, issue numbers, an author's voice, a different language or spelling convention;
> - leftover traces: licence fragments, `# Copyright`, `@author`, URLs, foreign module names, dead imports from another codebase;
> - a style break from the rest of the file or repo;
> - distinctive constants, tables, magic numbers or algorithm variants tied to a specific implementation;
> - polished, library-grade blocks (parsers, crypto, compression, numerical routines) that would be unusual to write from scratch here.
> Name the source only when you actually recognise it; never guess a source. Report in under 400 words; report nothing for clean files.

## 4. Verify, adversarially

Give the medium and high findings to one fresh Opus sub-agent, with the file paths and the claimed sources, under the same offline rule. Ask it to try to refute each one (common idiom? generated boilerplate? the only sensible way to write it? the project's own earlier code?) and return `confirmed`, `plausible` or `rejected`, in under 300 words. Drop `rejected` findings.

## 5. Report

Lead with a one-line verdict, then a table of code findings sorted by risk:

| Risk | Location | Evidence | Likely source | Licence (SPDX) | Licence type | Compatible with ours | Action |
|---|---|---|---|---|---|---|---|

- **Licence (SPDX)**: the identifier from ScanCode or the recognised source (`MIT`, `GPL-3.0-only`...); `unknown` when no source is identified.
- **Licence type**, and what copying under it requires:
  - **Permissive** (MIT, BSD, Apache-2.0, ISC...): keep the copyright and licence notice; Apache-2.0 also requires keeping its NOTICE file and stating changes.
  - **Weak copyleft** (LGPL, MPL-2.0, EPL...): the copied file, or the library, stays under its licence and its source must be offered.
  - **Strong copyleft** (GPL, AGPL): the whole program that includes it must be released under the same licence; AGPL also covers network use.
  - **Public domain** (Unlicense, CC0...): nothing required.
  - **No licence / proprietary**: all rights reserved; no right to copy at all.
  - **Non-software licence** (CC BY-SA, CC BY-NC...): not meant for code; treat as a conflict.
- **Compatible with ours**: compare with the project's licence (`LICENSE`, `pyproject.toml`): yes, yes with attribution, or no.
- **Risk**: high (a ScanCode notice or a confirmed recognised source under strong copyleft, no licence, a non-software licence, or a licence incompatible with ours), medium (strong Opus suspicion with an unknown source, or a permissive or weak-copyleft match whose obligations are not met), low (weak signal only, or a match whose obligations are already met).
- **Action**: one of rewrite from scratch, add attribution and licence notice, replace with the dependency it came from, or accept (with the reason).

Then a table of the datasets, sorted by risk:

| Risk | Dataset | Read at | Licence (from the docs) | Use in this project | Obligations met | Action |
|---|---|---|---|---|---|---|

- **Risk**: high (a non-commercial, NDA, no-redistribution or no-third-party licence while the project, or a product derived from the data, is commercial, shared or served beyond what the terms allow; or an `unknown` licence on data that leaves the organisation), medium (attribution or notice required and missing; licence `unknown` on internal use only), low (open terms and obligations met).
- **Action**: one of add attribution (where), check the contract or ask the provider, restrict the use or the audience, replace with an open source, or accept (with the reason). Licence lines in the docs are a summary, not the contract: say so when a finding rests on one.

Below the tables, give the count of code findings per licence type. Then list the layers that failed, the files nobody reviewed and the datasets whose licence was not found, and end with: "This is a technical triage, not legal advice."

Don't edit any code or docs: ask the user which actions to take.
