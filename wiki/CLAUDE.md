# Wiki schema

This folder is the project's knowledge base, kept as an LLM-maintained wiki (the pattern from Karpathy's "LLM Wiki" gist).
It holds what is **not obvious from reading the code**: how each package manager really behaves, why a rule exists,
what was tried and failed. Read `index.md` first. Humans and agents both follow the rules below.

## Layers

- `raw/` : sources, **never edited** after they are added. Real command output, CI logs, bug reports.
  Name them `YYYY-MM-DD-what-it-is.txt` (or `.md`). Say where they came from in the first lines.
- `pages/` : the wiki. One topic per page. The LLM writes and updates these; people review them in pull requests.
- `index.md` : catalog of every page, one line each, grouped by type. Updated on every change.
- `log.md` : append-only history. One entry per ingest, query that produced a page, or lint pass.
- `CLAUDE.md` : this file.

## Page format

Every page in `pages/` starts with this frontmatter:

```
---
title: Short name
type: concept | package-manager | gotcha | decision
sources: [paths, relative to the repo root, of the raw files or code this page rests on]
updated: YYYY-MM-DD
---
```

Then plain prose, short. Link other pages as `[text](other-page.md)`. Say what is **verified** (run on a real system or covered by
a test) and what is **not**. Never write a claim about a command's output or a file path that you have not seen.

## Operations

**Ingest** (new real output, a bug report, a new package manager):
1. Put the source in `raw/`.
2. Update every page it touches, or add one. A single source often touches several pages.
3. Update `index.md`, append to `log.md`.

**Query** (you answered a question that needed digging): if the answer will be useful again, file it as a page.

**Lint** (`python3 scripts/wiki_lint.py`, also run by `pytest`): every page has the frontmatter, every `sources:` path exists,
every link resolves, every page is in `index.md` and linked from somewhere, `log.md` entries are well formed.
Also read the pages for claims that newer sources have made stale, and fix or flag them.

## Log entry format

```
## [YYYY-MM-DD] ingest | what was added
## [YYYY-MM-DD] query | what was asked
## [YYYY-MM-DD] lint | what was found
```

followed by a line or two. Newest at the bottom, so `grep "^## \[" log.md | tail -5` shows the latest.

## Rules

- The wiki explains; it never decides. What the app may delete is decided only by `tracking.unsafe_reason` in the code,
  and the wiki must not be read at run time to loosen it.
- Do not duplicate what the code already says. Link to the file instead and write down the *why* and the *surprise*.
- When a page and the code disagree, the code wins: fix the page.
