# 09 · Explain why a change might matter

**Prerequisites** — Modules 05–06, unified diffs and breadth-first traversal.

**Goal** — Defend the direction and limits of an impact path. Watch [MIT · Version Control (Git)](https://missing.csail.mit.edu/2020/version-control/) for background, then trace this project from memory.

```text
base lines + patch → exact match → static rules → incoming edges → test suggestions
```

## Concepts and implementation

[apply_patch](../../backend/src/repomind/patches.py) reads file headers and hunk counts, checks paths, validates removed and context lines against the selected base and reconstructs proposed text in memory. A stale hunk fails. [compare](../../backend/src/repomind/review.py) can instead use two analyzed snapshots. It withholds unreliable symbol deltas when parsing or identity is ambiguous.

`affected` traverses incoming import edges up to four hops and a 40-item graph limit, subject to lower settings. The first discovered route provides a shortest explanation. One heuristic edge makes that route inferred. A pasted change has only the base graph. A new import in the proposal cannot by itself establish a new resolved consumer path.

[inspect_change](../../backend/src/repomind/review_rules.py) checks static differences. Tests associated through graph evidence differ from filename guesses. Optional local interpretation addresses one finding and cannot publish anything. Exact matching sacrifices fuzzy patch support for auditable coordinates.

## Interview check

**What if a caller uses a dynamic import?** Static traversal may miss it. Report incomplete coverage and propose a targeted runtime test for an authorized developer.

## Practice

Use the [demo diff](../DEMO.md). Work out acceptance for ages limit−1, limit and limit+1. Identify the consumer direction and propose a test for equality.

**Ready to move on when** — Explain why equality flips and why the two static warnings do not establish two real defects. Locate the stale-patch rejection in code.

[Official reference · Git diff format](https://git-scm.com/docs/diff-format) · [Roadmap](00-LEARNING-ROADMAP.md) · [Next module](10-GITHUB-AND-MCP.md)
