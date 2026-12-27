# Speedup Patterns

Read when profiling or accelerating pre-commit hooks, build pipelines, test suites, or live E2E verification loops.

## Profile First Rule

Record per-stage baseline wall-clock timings and assertion counts before editing; reject any speedup that reduces assertions.

## 1. Offline Gate & Build Acceleration

| Bottleneck | Speedup pattern | Required guardrail |
| --- | --- | --- |
| $O(N_{\text{files}})$ shell `awk`/`grep`/`sed` fork storms (worst on Windows/MSYS2) | Replace loops with a single-pass native runner (compiled regex / AST in Python, Node, Go, or Rust) reading each file once | Emit identical file:line diagnostics and fail closed on parse/IO errors |
| Cross-runtime subprocess spawns in unit tests | Execute logic in-process with cached fixture templates and fast mocked retry backoffs | Retain **1** real OS-lock / subprocess boundary test for integration fidelity |
| Serial check -> build -> test chains | **DAG-parallel pipeline** (see sketch below): single synchronous lockfile/restore -> concurrent static checks + parallel build configurations (e.g., Debug/Release with `--no-restore`) -> tests (e.g., `--no-build`) | Drain stdout/stderr pipes asynchronously to prevent deadlock; strip `GIT_INDEX_FILE`, `GIT_DIR`, `GIT_WORK_TREE` before hook-invoked worktree dry-runs |
| Monolithic `pre-commit` running full suite on docs edits | **Path-scoped tiered pre-commit**: `0 s` docs-only tier, tools-only tier, `TRIGGER_PATHS` mapping vs `--full` escalation | Gate tool self-tests to tool edits and assert `collected_tests > 0` so empty discovery fails |
| Pre-commit vs. codegen/asset Catch-22 deadlock | **Two-Tier Freshness Gate**: commit tier checks structural validity + prints non-blocking staleness notice; deploy/release tier enforces strict source-hash freshness | Run stage-scoped dirty checks against the staged index, never unrelated unstaged files |
| Negative compiler-guard tests mutating `src/` + unconditional cleans | Inject negative fixtures from `$TMPDIR` into validation-only targets; use incremental copies (e.g., MSBuild `PreserveNewest` / `SkipUnchangedFiles` instead of unconditional `RemoveDir`) | Confirm `$TMPDIR` fixture cleans up in `finally` and never touches working tree |
| Redundant re-verification of unchanged Release trees | Write full-tree SHA-256 verification stamps inside build/cache dirs (e.g., `obj/`, `.cache/`) keyed on source hashes + toolchain version + flags | Invalidate automatically on any input, lockfile, or compiler-flag change |
| Local cross-OS matrix builds | Build host-OS native targets locally; gate cross-OS matrices to publish/release CI | Keep platform-abstraction checks compiling locally on host OS |

```text
[lockfile / restore once (sync)]
        |
        +---> [static checks / lint / parity (single-pass)]
        +---> [build Debug   (e.g., --no-restore)] ---> [unit tests (e.g., --no-build)]
        +---> [build Release (e.g., --no-restore)] ---> [artifact census + hash stamp]
```

**Path-Scoped Tiered `pre-commit` Matrix**

| Changed paths | Tier run | Freshness rule |
| --- | --- | --- |
| Docs/markdown only (`*.md`) | `0 s` docs-only (link/encoding check) | Skip build/tests |
| Tooling/hook scripts only | Tool self-tests asserting `collected_tests > 0` | Structural validity only |
| Paths matching `TRIGGER_PATHS` | Affected target build + scoped unit tests | Non-blocking staleness notice |
| `--full` / cross-cutting config / release | Complete DAG pipeline + artifact census | Strict source-hash freshness |

**Hook-Invoked Worktree Dry-Run Hygiene**

Strip Git hook environment variables before invoking dry-run builds, checkouts, or nested `git` commands inside a linked worktree so they never mutate the caller's index:

```python
import os, subprocess

clean_env = {k: v for k, v in os.environ.items()
             if k not in {"GIT_INDEX_FILE", "GIT_DIR", "GIT_WORK_TREE"}}
subprocess.run(cmd, env=clean_env, check=True)
```

Also run dirty checks against the **staged index** (`git diff --cached --name-only`) rather than failing on unrelated unstaged edits in the working tree.

## 2. Live / E2E Loop Acceleration

| Bottleneck | Speedup pattern | Required guardrail |
| --- | --- | --- |
| Full process cold restart per code tweak | **Working-tree hot-reload**: when applicable, shadow-copied reloadable module + immutable snapshot swap, `<1 s` pure-logic loop, background byte prefetch, file-stability debounce | AST-ban mutable module-static session caches; swap **versioned immutable snapshots** atomically |
| Cold-start races (503 / partial-state reads on boot) | **Telemetry hydration barrier**: pre-seed health/readiness state *before* socket bind, and gate inbound test commands until the first live loop/tick/ready event completes | Bound barrier wait with an explicit timeout and dump startup logs on failure |
| One process launch per E2E scenario | **Single-session fixture/batch chaining** with main-thread dispatch | Explicitly reset domain state between scenarios and assert clean baseline before each case |
| Splash screens, updaters, consent wrappers | Add explicit test-only cold-start wrapper/splash bypass flag | Keep production startup default unchanged; never bundle test flag into Release defaults |
| Fixed `sleep(N)` polling waits | **Quiescence predicate**: `(minFloor && writeQueuesEmpty && inFlightWritesDone && predicate())` | Exclude ambient background read traffic (health/metrics polling) from busy counters |
| Autosave / compaction / throwaway setup drag | Auto-suppress autosave, compaction, and scratch persistence during test runs | Restore original config/flags unconditionally in `finally`/teardown even on abort |
| Long real-time transit or warmup windows | **Dynamic virtual clock scaling**: `4x-8x` during transit/warmup, `1x` inside precision assertion windows, statistical early-stop on convergence | Pin random seed and verify `1x` parity for timing-sensitive assertions |
| Global `TRACE`/`ALL` log I/O bottlenecks | Default to `INFO`; clear persisted user-profile `TRACE`/`ALL` overrides that attach *after* CLI flags (with explicit backup/restore); toggle `DEBUG` per subsystem at runtime | Guard log readers with `mtime >= launchTimestamp` so lazy file truncation never reads stale runs |

**Telemetry Hydration Barrier Sequence**

```text
1. Pre-seed health/readiness state = "starting"
2. Bind control/HTTP socket (no connection-refused races)
3. Start runtime/worker loop & await first live loop/tick/ready event
4. Atomically swap versioned immutable snapshot & set ready = true
5. Open inbound command gate (reject pre-ready test actions cleanly, not silently)
```

## 3. Decoupled Two-Phase Verification

Split expensive live E2E runs into two strictly decoupled phases so runtime debugging never wastes time waiting on human/visual judgment or vice versa:

**Phase A — Live Capture (Runtime Only)**
1. Run core runtime scenarios **first**; load optional extensions/plugins **last**.
2. Back up any gitignored user/runtime config before mutation and restore it inside `finally`/teardown.
3. Capture raw logs, per-target outputs (`app_<target>.log`), state dumps, and screenshots keyed by scenario ID.
4. Execute **zero-process teardown** (confirm no lingering child processes, locks, or bound ports remain).
5. Write `PHASE_A_COMPLETE.json` recording commit SHA, timestamps, exit codes, active flags, artifact paths, and SHA-256 hashes.

**Phase B — Offline Inspection (Zero Live Process)**
1. Inspect **100%** of captured visuals and downstream outcome deltas offline against pre-frozen acceptance thresholds.
2. Run the machine coverage gate asserting zero missing scenarios, zero `skipped` required checks, and non-empty activation counts.
3. Reconcile the honest `DEFECTS.md` register from raw Phase A evidence; if a capture is missing or stale, re-run Phase A and regenerate `PHASE_A_COMPLETE.json` instead of inferring outcomes.

## Speedup Verification Checklist

- [ ] Before/after wall-clock table recorded per stage on identical hardware and cache state (cold vs warm labeled separately).
- [ ] Total assertion count and failing-fault sensitivity equal or exceed baseline (run one seeded fault or check coverage delta).
- [ ] Zero leftover background processes, `$TMPDIR` fixtures, or un-restored gitignored configs after exit or abort.
- [ ] Inner-loop commit gates avoid Catch-22 deadlocks while deploy/release gates still enforce strict source-hash freshness.
