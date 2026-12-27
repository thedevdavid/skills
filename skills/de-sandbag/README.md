# De-Sandbag

Portable Agent Skills package for auditing and remediating AI-agent sandbagging, rigged or vacuous tests, spec weakening, purity theater, nanny hooks, doc sprawl, and slow verification pipelines.

Lives in [`thedevdavid/skills`](https://github.com/thedevdavid/skills) at `skills/de-sandbag/`.

## Install

```sh
npx skills add thedevdavid/skills --skill de-sandbag
```

Or copy manually into `~/.agents/skills/de-sandbag` (shared by Codex / Cursor / Grok-compatible layouts). For Claude Code, symlink or copy into `~/.claude/skills/de-sandbag`.

## Use

This skill is **manual-only** (`disable-model-invocation: true` in `SKILL.md` and `policy.allow_implicit_invocation: false` in `agents/openai.yaml`), so it adds zero default background context load. Invoke it explicitly with `/de-sandbag` or `$de-sandbag` and pick a mode:

- **Mode A — Forensic Audit Only (Read-Only):** Scan git/refs/worktrees, tracker edit history, primary-source wiring, parameter math, test oracles, and release artifacts without editing repo files.
- **Mode B — Gate, Rule & Pipeline De-Bloat / Speedup:** Profile gates, remove ceremony and Catch-22 deadlocks, slim `AGENTS.md`/`CLAUDE.md`, and accelerate offline and live loops.
- **Mode C — Full Truth-First Remediation:** Run the 4-wave sequence (truth/gates → toolchain/ground truth → Release hardening/core fixes/capabilities → un-rigged E2E/review/live verification/sweep).

## Script Requirements

- `scripts/repo_forensics.py` and `scripts/tracker_forensics.py` require **Python 3.9+ standard library only** and run strictly read-only.
- Live GitHub issue/PR edit-history audits use the optional `gh` CLI; `--input-json` works fully offline.

Workflow: [SKILL.md](SKILL.md). References: [failure-taxonomy.md](references/failure-taxonomy.md), [forensic-playbook.md](references/forensic-playbook.md), [speedup-patterns.md](references/speedup-patterns.md), [rule-slimming-guide.md](references/rule-slimming-guide.md).
