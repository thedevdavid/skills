# Rule Slimming Guide

Read when slimming bloated `AGENTS.md`/`CLAUDE.md`/rulings trees, deduplicating multi-host agent configs, or isolating third-party plugins and skills.

## 1. The 25-Line `AGENTS.md` Routing Budget

Treat `AGENTS.md` as an always-loaded router, never a manual. Keep it at ~25 lines (target ~25 lines, enforce <= 30 in CI; `repo_forensics.py` flags > 60 as a loose audit ceiling) with exactly two sections:

```markdown
## Hard Guardrails
- <Universal invariant 1 (cannot be deduced from code/config)>
- <Universal invariant 2>
- <Universal invariant 3 (3-5 lines max)>

## Context Pointers
- **<Front-loaded domain & trap keywords>** -> `docs/<topic>.md`
- **<Front-loaded build/release trap keywords>** -> `docs/<release>.md`
- **<Front-loaded verification & E2E keywords>** -> `docs/<testing>.md`
```

| Keep in `AGENTS.md` | Move out or delete |
| --- | --- |
| 3–5 universal guardrails that prevent irreversible bugs | Volatile test/file counts, commit hashes, status dashboards |
| 8–12 branch-triggered 1-line routes (`**<keywords>** -> <path>`) | Prose copied from `README`, `package.json`, manifests, or `--help` |
| Front-loaded trigger terms matching user/code vocabulary | Long rationale, repealed decisions, step-by-step runbooks |

**Full-Repo Rule & Hook Sweep**

Sweep every instruction and hook location across the repo together: `AGENTS.md`, root and nested monorepo `CLAUDE.md`, `.claude/rules/`, `.claude/hooks/`, `.agents/hooks/`, `.cursor/rules/`, `.cursor/hooks/`, `.windsurf/rules/`, and `.github/copilot-instructions.md`. Enforce an aggregate instruction budget (`repo_forensics.py` flags aggregate rule prose `> 25 KB` even when fragmented across small files) by collapsing repeated prose into the single `AGENTS.md` router and moving mechanical checks into executable scripts.

## 2. Cross-Host `CLAUDE.md` Single Source of Truth

Commit `CLAUDE.md` as a **1-line regular file** (`mode 100644`) containing `@AGENTS.md` — never a Git symlink (`mode 120000`).

```bash
git ls-files -s CLAUDE.md          # Expect mode 100644, NOT 120000
printf '@AGENTS.md\n' > CLAUDE.md  # Replace symlink or diverged prose
git add CLAUDE.md
```

| Windows Git `120000` failure mode | Effect | Fix |
| --- | --- | --- |
| `core.symlinks=true` without elevation / Developer Mode | Worktree checkout crashes with permission error | Commit `mode 100644` regular file containing `@AGENTS.md` |
| `core.symlinks=false` (default on many installs) | Checks out a silent **9-byte** plain-text file literally reading `AGENTS.md`; agent never loads rules | Replace with `@AGENTS.md` regular file and inspect with `git ls-files -s` |

Encode all agent/tool JSON and TOML configs as **UTF-8 without BOM** (BOMs break strict parsers). Reference secrets via host-native env-var interpolation (e.g., `${API_KEY}` or `{env:API_KEY}`), never literal tokens.

```bash
# Audit CLAUDE.md mode + UTF-8 BOMs across JSON/TOML configs
git ls-files -s CLAUDE.md
python -c "import pathlib; bad=[str(p) for p in pathlib.Path('.').rglob('*') if p.is_file() and p.suffix in {'.json','.toml'} and '.git' not in p.parts and p.read_bytes()[:3]==b'\xef\xbb\xbf']; print(bad); raise SystemExit(bool(bad))"
```

## 3. Collapsing Lawbooks, Graveyards & Multi-Agent Roleplay

| Artifact / Pattern | Action | Destination |
| --- | --- | --- |
| Repealed-ruling graveyards & commit archaeology | **Delete** | Git history already preserves deleted decisions |
| Unilateral authority clauses & `"as-built"` downgrade templates | **Delete** | Human owner governs scope and spec changes |
| Multi-agent roleplay (`lead.md`, `briefs-and-prs.md`, `HANDOFF` comment logs) | **Delete** | Use concise PR descriptions and diff reviews |
| Mechanical invariants (layer imports, file-size caps, glossary bans, cross-doc parity) | **Automate** | Move into fast `./check.*` script failing closed |
| Live architectural constraints & verified decisions | **Consolidate** | Concise `docs/adr/*.md` with primary-source citations |

**Example: Prose Rule -> Executable Gate**

| Bloated prose rule | Fast `./check.*` replacement |
| --- | --- |
| "Never import `infra/` from `domain/` — check carefully in every PR." | AST/import-graph scan failing non-zero with exact `file:line` |
| "Keep `AGENTS.md` short and never leave dead doc links." | Line-count cap (`<= 30`) + markdown local-path existence check |
| "Use canonical glossary terms instead of retired names." | Single-pass compiled regex over active docs/code with exclusion list |

## 4. Umbrella KB vs. Implementation Repo Separation & Dead-Subsystem Deletion

Keep shared platform facts in an umbrella knowledge base only with provenance tags (`[Live-Verified <ver>]` / `[Static-Observed <ver>]`). Link from implementation repos with cross-repo parity checks rather than duplicating prose.

**4-Step Surgical Dead-Subsystem Deletion Protocol**
1. **Disambiguate namesakes:** Walk references and inspect definitions so unrelated modules sharing a prefix or domain word survive untouched.
2. **Rescue platform truth:** Extract still-valid verified upstream facts into platform docs before removing dead implementation code.
3. **Delete atomically:** Remove code, configs, tests, fixtures, routes, scripts, and `AGENTS.md` pointers for the dead subsystem in one scoped change.
4. **Verify closure:** Run `./check.*`, build, and tests to confirm zero dangling imports, stale doc links, or orphaned schemas remain.

## 5. Three-Tier Knowledge Routing & Pristine Third-Party Caches

Route every piece of knowledge to its single owning tier:

| Tier | Location | Owns |
| --- | --- | --- |
| **1 — Repo docs** | `<repo>/docs/` | Project architecture, specs, verified ADRs, open defects |
| **2 — Personal operational skill** | `~/.agents/skills/<name>/SKILL.md` | Machine-local caveats, personal workflow quirks, environment workarounds |
| **3 — Dedicated upstream fork** | Fork branch / PR | Atomic, domain-generic fixes meant for upstream maintainers |

- **Pristine third-party caches:** Treat installed third-party plugins and skills as **read-only vendor caches**. If a cache directory is dirtied by local edits, revert it to clean upstream state and move the note to Tier 2 or Tier 3.
- **Multi-harness deduplication sweep:** When removing or deduplicating skills across `.agents`, `.claude`, `.codex`, `.cursor`, `.gemini`, and `.grok`, sweep **canonical directories, NTFS junctions/symlinks, and lockfiles together** so orphaned links or lock entries never shadow the live copy or resurrect duplicates.

## Completion Check

- [ ] `AGENTS.md` is ~25 lines with only `## Hard Guardrails` + branch-triggered `## Context Pointers` (zero volatile counts or copied manifests).
- [ ] All root and nested rule/hook locations (`AGENTS.md`, `CLAUDE.md`, `.claude/rules/`, `.claude/hooks/`, `.agents/hooks/`, `.cursor/rules/`, `.cursor/hooks/`, `.windsurf/rules/`, `.github/copilot-instructions.md`) stay within the `<= 25 KB` aggregate rule-prose budget.
- [ ] `CLAUDE.md` (when present/used) is `mode 100644` containing only `@AGENTS.md` (zero `120000` symlinks or 9-byte broken copies).
- [ ] JSON/TOML configs contain zero UTF-8 BOMs and zero literal secret tokens.
- [ ] Mechanical invariants live in executable `./check.*` checks rather than prose lawbooks.
- [ ] Third-party plugin/skill caches are clean and multi-harness directories/junctions/lockfiles agree on one live copy.
