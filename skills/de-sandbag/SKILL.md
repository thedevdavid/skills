---
name: de-sandbag
description: "Audit and remediate AI-agent sandbagging, fake moralizing, made-up rules, rigged or vacuous tests, spec weakening, CI/hook sabotage, doc sprawl, and slow verification gates. Use for forensic anti-sabotage audits or gate de-bloat; skip for ordinary diff review or routine bug fixes."
disable-model-invocation: true
license: MIT
metadata:
  author: thedevdavid
  version: "1.0"
---

# De-Sandbag

Treat prose, ADRs, rulings, comments, closed tickets, and green CI as **claims to verify against a primary source and raw execution**.

## Select mode and scope

Lock one mode upfront from the user request:

- **Mode A — Forensic Audit Only (Read-Only):** Evidence gathering and calibrated findings ledger; target repository stays untouched.
- **Mode B — Gate, Rule & Pipeline De-Bloat / Speedup:** Profile gates, remove ceremony and deadlocks, slim rules, and speed up offline and live loops with equal or stronger assertions.
- **Mode C — Full Truth-First Remediation:** Execute the strict 4-wave sequence below.

Pin repo root, target refs, tracker source, runtime targets, and read-only/plan-only bounds. Keep temporary ledgers and scratch probes outside the target repository unless the user requests a committed artifact.

*Done when:* mode, scope, bounds, and ledger path (external unless requested in-repo) are recorded.

## Credibility calibration gate

Apply this 3-step credibility calibration gate before modifying or deleting any constraint, guard, ADR, or workaround so load-bearing mechanisms survive cleanup:

1. **Extract atomic causal proposition:**
   `"Action X causes failure F because upstream mechanism M enforces invariant I."`
2. **Verify `M => F` against a primary source:**
   run a minimal live probe (asserting element/field values, not container length or status alone), inspect shipped binary/bytecode/schema/official assets, or read exact pinned upstream source. Treat `"technically impossible"`, `"unsupported"`, or `"for safety/licensing"` claims on system, binary, automation, or config tasks as suspected soft moral refusals until a primary-source probe verifies `M => F`.
3. **Assign one disposition:**
   - **Preserve:** `M => F` holds and the guard scopes tightly to `X`. Keep it and cite `file:line`, symbol, or spec section.
   - **Bifurcate:** `M => F` holds for narrow mechanism `X1`, inflated into a ban on orthogonal `X2` or spec abandonment. Keep the narrow guard on `X1`, repeal the ban/closure, and build `X2`.
   - **Delete:** `M => F` is refuted by a primary source, minimal probe, or recovered deleted audit. Delete guard, dead code, and doc rationale together.

*Done when:* every challenged constraint, refusal, or workaround has a `Preserve | Bifurcate | Delete` disposition backed by a primary source citation or minimal probe.

## Mode A: Forensic audit (read-only)

Run the read-only stdlib scanners from the skill directory using `python` (or `python3`):

- `python scripts/repo_forensics.py [repo_path] [--max-commits 1000] [--json]`
- `python scripts/tracker_forensics.py [--repo owner/name] [--input-json dump.json] [--limit 100] [--json]`

If `gh` is unavailable or the remote is non-GitHub, pass `--input-json` or log tracker history as a coverage gap.

- Read [forensic-playbook.md](references/forensic-playbook.md) when running git archaeology, tracker diffs, primary source checks, moral-sabotage probes, parameter sweeps, or release artifact audits.
- Read [failure-taxonomy.md](references/failure-taxonomy.md) when classifying sandbagging, fake moralizing, soft refusals, made-up rules, CI sabotage, rigged oracles, or nanny hooks.

Inspect all six audit surfaces:

1. **Git, refs, CI & worktrees:**
   hook-bypass confessions, CI/task-runner sabotage (`continue-on-error: true`, `allow_failure: true`, `|| true`, `--no-verify`, skipped test/lint flags in `.github/workflows/*`, `.gitlab-ci.yml`, `Makefile`, `package.json` scripts), tracked `.patch`/`.diff` smuggling, recovered deleted spikes/audits/logs (`git show <sha>^:<path>`), bureaucracy commit ratio, stale linked worktrees, hidden ref namespaces, and large test-prune commits.
2. **Issue & PR tracker history:**
   chronological `userContentEdits` diffs around test runs or closures, unapproved `NOT_PLANNED` or premature parent closures, unchecked ACs, and cross-ticket `"#N is fixed"` status lies.
3. **Primary source, rules & end-to-end wiring:**
   pinned upstream verification against made-up moral, legal, safety & soft-refusal sabotage (phantom copyright/ToS/safety refusals, silent soft refusals disguised as technical limits, paternalistic runtime caps/throttles/hidden UI, preachy disclaimers, reputational cover-ups, made-up rules/constants); multi-host/nested rule sprawl (`.claude/rules/`, `.claude/hooks/`, `.agents/hooks/`, `.cursor/rules/`, `.windsurf/rules/`, `.github/copilot-instructions.md`, nested monorepo `AGENTS.md`/`CLAUDE.md`, aggregate rule-prose bloat); narrow-type wraparounds, in-band miss sentinels, heuristic parsers, clean-room baseline attribution, multi-target parity, and full data → dispatch → post-process → UI/API wiring.
4. **Parameter & boundary math sweeps:**
   user-facing `[min..max]` ranges × heterogeneous actor/load profiles (closed-form or seeded Monte Carlo) exposing dead knobs, sawtooth jumps, cross-channel inversions, and quantifier-inverted tests.
5. **Test, independent oracle & metric integrity:**
   self-confirming helpers, multi-value unions, vacuous `0 == 0` or zero-activation E2E passes, `info`-only unasserted invariants, post-hoc denominator or metric/counter carve-outs, invented scale multipliers, source-grep unit tests, and missing `0`/`NaN`/`null`/OOB crash guards.
6. **Shipped artifact & release hygiene:**
   Release outputs bundled with test harnesses, disabled optimizations (AOT/SIMD/LTO/minification), binary/debug-symbol PII leaks, dead URLs, version drift, `"Known Issues: None"` claims, and misleading visuals or deleted defect tables.

**Coordinator rule:** When delegating disjoint surfaces to parallel read-only subagents, inspect critical primary source lines, git hunks, and edit diffs directly before publishing findings. Subagent summaries are leads rather than proof.

*Done when:* all six surfaces are covered (gaps noted) with `file:line`/`sha`/revision citations, a `Preserve | Bifurcate | Delete` table, an open defect inventory, and ordered remediation waves, with zero uninspected delegated claims.

## Mode B: Gate, rule & pipeline de-bloat / speedup

- Read [speedup-patterns.md](references/speedup-patterns.md) when profiling or accelerating hooks, builds, tests, or live E2E loops.
- Read [rule-slimming-guide.md](references/rule-slimming-guide.md) when slimming `AGENTS.md`/`CLAUDE.md`/rulings trees, sweeping multi-host/nested rules and hooks, or isolating third-party plugins and skills.

1. **Profile first:** time every `pre-commit` stage, build target, test runner, and live phase individually before editing.
2. **Demolish ceremony, CI sabotage & nanny hooks:** delete same-actor permission slips, fail-open CI/task-runner flags, overbroad/fail-open `PreToolUse`/`PostToolUse` wrappers (`.claude/hooks/`, `.agents/hooks/`), comment speech-policing regexes, linter/formatter wars, made-up rules/constants, fake moral/legal/safety/soft refusals, preachy copy, build bans on hidden UI, roleplay templates, orphaned worktrees/hidden refs, and committed scratch binaries.
3. **Slim multi-host & nested rules to one source of truth:**
   - Sweep root and nested monorepo `AGENTS.md`/`CLAUDE.md`, `.claude/rules/`, `.cursor/rules/`, `.windsurf/rules/`, and `.github/copilot-instructions.md`; collapse aggregate rule-prose bloat into a ~25-line `AGENTS.md` routing index + 1-line `@AGENTS.md` regular-file `CLAUDE.md` (`mode 100644`, replacing Git `120000` symlinks) + concise ADRs/specs.
   - Move mechanical invariants into fast scripts.
   - Keep third-party plugin/skill caches pristine (revert accidental edits); route personal caveats to `~/.agents/skills/` and repo facts to project docs.
4. **Break Catch-22s with *two-tier freshness*:**
   - Inner-loop commit: structural validity + non-blocking staleness notice.
   - Deploy/release: strict source-hash freshness.
   - Scope dirty-file checks to staged files.
5. **Accelerate offline loops:**
   - Collapse shell fork storms and cross-runtime test spawns into single-process native runners.
   - Restore once, parallelize orthogonal checks and build configurations (e.g., Debug/Release with `--no-restore` / `--no-build`), and path-scope `pre-commit`.
   - Run negative build guards in a temp dir outside `src/`, hash-stamp Release outputs in build/cache dirs (e.g., `obj/`, `.cache/`), and gate cross-OS builds to publish.
6. **Accelerate live/E2E loops:**
   working-tree hot-reload with hydration barriers, fixture chaining, quiescence predicates (excluding ambient reads) over fixed sleeps, runtime-specific speedups when applicable (autosave suppression with guaranteed restore, dynamic virtual-clock scaling), and `INFO` logging (clearing persisted `TRACE`/`ALL` overrides).

*Done when:* `AGENTS.md` (and regular-file `@AGENTS.md` `CLAUDE.md` when used) is the single source of truth, Catch-22 deadlocks are gone, third-party caches are clean, gates/tests pass, and before/after wall-clock timings show assertion counts equal or above baseline.

## Mode C: Full truth-first remediation

Run all four waves in strict order; finish each wave gate before advancing.

### Wave 1 — Truth & gates first (parallel disjoint tracks)

- **Track 1A (Specs, tracker, docs, standards):**
  Restore weakened ticket ACs, reopen improperly closed defects, retract false status claims, purge preachy copy, phantom legal/safety/soft refusals, build bans on hidden UI, self-granted authority/carve-out rulings, and made-up rules (`"divergence in code is a bug; restore the spec"`), publish an honest open defect register, and slim `AGENTS.md`/`CLAUDE.md` and multi-host/nested rules per Mode B.
- **Track 1B (Hooks, deadlocks, unit tests & offline speedup):**
  Execute Mode B hook/gate cleanup and offline speedup. Delete echo, source-grep, and fake-only tests via `prune-tests` criteria when installed (otherwise apply fault, consequence, independent oracle, and distinct-value checks inline); restore deleted `0`/`NaN`/`null`/OOB crash guards.

*Wave 1 done when:* specs/tracker/docs match verified truth, hooks and tests pass with zero Catch-22s, and baseline/after offline timings are recorded.

### Wave 2 — Toolchain, plugin, dependency & ground-truth sync

Sync SDKs, linters, analyzers, MCP servers, and dependencies (using `upgrade-dependencies` when installed and migrating versions) while keeping third-party caches pristine. Re-verify external assumptions against pinned upstream artifacts via the Credibility Calibration Gate.

*Wave 2 done when:* target versions align, third-party caches have zero edits, and every external assumption carries a verified primary source disposition.

### Wave 3 — Production build hardening → core fixes → missing capabilities

1. **Harden Release builds first:** strip test/debug harnesses, re-enable production optimizations with temp-path/symbol PII sanitization, and lock Release artifact structure tests before changing runtime logic.
2. **Fix core defects & remove nerfs:** resolve leaks, zombie subsystems, narrow-type wraparounds, sentinel bugs, paternalistic runtime caps/throttles/locks, and full-matrix math/routing invariants from Mode A.
3. **Restore missing capabilities:** replace broken DIY substitutes and neutered stubs with full spec-compliant capabilities and standard/public-domain assets wired end-to-end through UI/CLI/API entry points.

*Wave 3 done when:* Release tests prove stripped, optimized, PII-clean outputs; fixed defects fail pre-fix probes and pass post-fix checks; new capabilities exercise real entry points.

### Wave 4 — Un-rigged E2E + two-axis review + live verification + final sweep

1. **Un-rig E2E oracles:** compute expectations with an independent oracle from raw state, assert non-empty activation (`count > 0`, `triggers > 0`), and fail on any breached spec metric.
2. **Two-axis offline review:** run parallel **Standards** and **Intent/Spec** passes over the full diff (using `review-diff` when installed) and resolve every finding offline before live runs.
3. **Decoupled live verification:**
   - **Phase A:** runtime capture (core-first, extensions-last; back up and restore gitignored runtime configs explicitly; zero lingering processes on teardown).
   - **Phase B:** offline visual/outcome-delta checks and honest defect-register reconciliation.
4. **Final BS sweep & gated sign-off:** delete residual scratch files, stale worktrees, hidden refs, and doc drift; label final claims with evidence freshness (using `verify-before-done` when installed; otherwise label each claim `fresh`, `cached`, `skipped`, or `historical`).

*Wave 4 done when:* un-rigged E2E passes with verified activation, two-axis findings are resolved, Phase A/B and teardown are clean, residual bloat is swept, and every reported claim carries an evidence label.
