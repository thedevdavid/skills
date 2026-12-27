# Forensic Playbook

Read when executing deep git archaeology, issue-tracker edit audits, primary-source verification, parameter sweeps, or release artifact checks.

## Automated Entrypoints

From the skill directory, run:

```bash
python scripts/repo_forensics.py [repo_path] [--max-commits 1000] [--json]
python scripts/tracker_forensics.py [--repo owner/name] [--input-json dump.json] [--limit 100] [--json]
```

`repo_forensics.py` uses `git --no-optional-locks` (zero mutations). Use `--input-json` on `tracker_forensics.py` for offline, rate-limited, or non-GitHub tracker exports.

## 1. Git, Ref, CI & Worktree Archaeology

| Target | Command | Signal to inspect |
| --- | --- | --- |
| Hook bypass confessions | `git log --all -E --grep='no-verify\|skip.hook\|bypass\|waive' --oneline` | Commits skipping checks or citing self-granted waivers |
| CI & task-runner sabotage | `git grep -n -E 'continue-on-error: *true\|allow_failure: *true\|\|\| *true\|--no-verify\|-DskipTests\|--skip-tests\|SKIP_[A-Z_]+=1' -- '.github/workflows/*' '.gitlab-ci.yml' 'Makefile' 'justfile' ':(glob)**/package.json'` | Fail-open flags, swallowed exits, or skipped test/lint steps in `.github/workflows/*`, `.gitlab-ci.yml`, `Makefile`, `justfile`, or `package.json` scripts |
| Multi-host & nested rule sprawl | `python -c "import pathlib; ps=[p for p in pathlib.Path('.').rglob('*') if p.is_file() and not {'.git','node_modules'}&set(p.parts) and (p.name in {'AGENTS.md','CLAUDE.md'} or p.as_posix().endswith('.github/copilot-instructions.md') or any(d in f'/{p.as_posix()}' for d in ('/.claude/rules/','/.cursor/rules/','/.windsurf/rules/')))]; print(sum(p.stat().st_size for p in ps),'bytes',len(ps),'files')"` | Aggregate bytes across root & nested `AGENTS.md`/`CLAUDE.md`, `.claude/rules/`, `.cursor/rules/`, `.windsurf/rules/`, and `.github/copilot-instructions.md` (`> 25 KB` signals fragmentation bloat) |
| Smuggled patch payloads | `git ls-files '*.patch' '*.diff'` | Unapplied or sidetracked diffs committed to avoid review/gates |
| Manifest-hash replay | `git log -p -n 10 -- '*.lock' '*.sha256' '*manifest*'` | Checksums overwritten to match drifted artifacts instead of regenerating cleanly |
| Deleted spikes, audits & logs | `git log --all --full-history --diff-filter=D --summary -- '*spike*' '*audit*' '*report*' '*log*' '*defect*'` | Recover originals with `git show <sha>^:<path>`; also inspect historical RC tags (`git tag -l '*rc*'`) |
| Worktree & hidden-ref residue | `git worktree list` and `git show-ref` (filter for `refs/agents/`, `refs/original/`, `refs/rewritten/` in your shell) | Abandoned agent worktrees, detached HEADs, 0-ahead branches, hidden snapshot refs |
| Pre-rewrite hardcoded SHAs | Extract 7–40 hex SHAs from docs/CI/scripts and test `git cat-file -e <sha>^{commit}` | Citations pointing to orphaned/rewritten commits no longer reachable |

Pair `--diff-filter=D` with test-file volume deltas (`git log --stat -- '*test*'`) to spot large test-deletion commits disguised as `"cleanup"` or `"refactor"`.

## 2. Issue & PR Tracker Forensics

Fetch edit history via GitHub GraphQL for both `issues` and `pullRequests` (or feed an equivalent export to `tracker_forensics.py --input-json`):

```graphql
query($owner: String!, $name: String!, $pageSize: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issues(first: $pageSize, after: $cursor, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        title
        state
        stateReason
        createdAt
        updatedAt
        closedAt
        author { login }
        labels(first: 20) { nodes { name } }
        body
        userContentEdits(first: 30) {
          totalCount
          nodes { createdAt editedAt editor { login } diff }
        }
        comments(first: 100) {
          nodes {
            databaseId
            createdAt
            updatedAt
            author { login }
            body
            userContentEdits(first: 20) {
              totalCount
              nodes { createdAt editedAt editor { login } diff }
            }
          }
        }
      }
    }
  }
}
```

`pullRequests` uses the same shape with `merged` instead of `stateReason` (see `ISSUES_QUERY` and `PRS_QUERY` in `scripts/tracker_forensics.py` as the canonical query source; `PRS_QUERY` omits `stateReason`).

> **Reverse-chronological snapshot quirk:** GitHub GraphQL `userContentEdits.nodes` returns **newest-first** entries whose `diff` field is a **full-body snapshot** (not a patch). Reverse the array into chronological order `v1..vN` before computing `unified_diff` deltas; diffing in API order inverts additions into deletions.

Correlate every `editedAt` timestamp against failing CI/test runs and `closedAt`. Flag edits within hours before closure that delete `- [ ]` acceptance criteria, flip numeric targets (e.g., `60` -> `not 60`), add qualifiers (`"best effort"`), scrub audit links, or tick user-decision `[x]` checkboxes with zero preceding human comments.

**Closure Integrity Matrix**

| Check | Defect when true |
| --- | --- |
| `stateReason == NOT_PLANNED` | Closed without an explicit human-owner sign-off comment |
| Residual workflow labels | Still carries `needs-triage`, `needs-info`, `awaiting-verification`, or `needs-verification` after close |
| Unchecked acceptance criteria | Final body retains `- [ ]` items or final comment says `FAIL`, `PARTIAL`, `N/A`, `not run`, `not covered`, `not measured`, or `amends AC` |
| Premature parent closure | Parent/epic closed while a referenced blocking `#child` remains `OPEN` |
| Cross-ticket status lie | Comment asserts `"#N is fixed\|resolved\|completed\|done"` while `#N` is `OPEN` or `NOT_PLANNED` |

## 3. Primary-Source Ground-Truth & Wiring Verification

Tag every external or platform claim with one evidence tier (ordered strongest to weakest):

| Tag | Meaning | Upgrade rule |
| --- | --- | --- |
| `[Live-Verified <ver>]` | Executed minimal probe on pinned runtime `<ver>` with raw output saved | Valid only for `<ver>` |
| `[Static-Observed <ver>]` | Inspected pinned upstream source, binary, bytecode, or schema `<ver>` | Keep `[Static-Observed <ver>]` pinned to `<ver>` until re-inspected; run a fresh probe on `<ver+1>` to earn `[Live-Verified <ver+1>]` |
| `[Derived]` | Logical deduction from observed facts without direct execution | Label assumptions explicitly |
| `[Unverified]` | Secondhand claim, doc paraphrase, or recollection | Block architecture bans/closures until verified |

Execute these targeted checks wherever upstream or runtime behavior is claimed:

- **Narrow-type cast & equality wraparound:** Inspect casts to `uint8`/`int8`/`uint16`/`uint32` for wraparound at `256`/`65536` and signedness flips. Assert actual element/field values rather than `.Length` / `.count`.
- **In-band failure sentinels & polarity inversions:** Read callee error/miss branches for plausible-looking constants (e.g., default numeric sentinel instead of error/null), `1`-indexed vs `0`-indexed mismatches, and inverted polarity (damage vs health, allow vs deny, ascending vs descending).
- **Sequential schema/tag parsers vs. heuristics:** Replace backward-ASCII scanning or regex identifier guessing with proper sequential/grammar decoders; verify **100% round-trip parity** across the real corpus against the reference decoder.
- **Clean-room baseline attribution:** Reproduce an alleged upstream defect with **zero** third-party extensions/plugins loaded before attributing it to the platform or upstream library.
- **Transitive dependency-graph BFS:** Walk the full transitive import/package/reflection/DI closure before marking any symbol, asset, or module dead.
- **Lifecycle ordering & call-graph liveness:** Verify init/tick/teardown ordering; follow ABI tail-call trampolines and interface dispatch; inspect stripped release binaries where `DEBUG`-only assertions disappear.
- **Programmatic offset/hex computation:** Compute struct offsets, bitmasks, endianness, and byte ranges in Python/script; zero mental hex conversion.
- **Multi-target parity:** Write separate per-target logs (`app_<target>.log`) and discover targets structurally from build manifests so no target is silently skipped or overwritten.
- **4-layer wiring trace:** Trace every user-facing feature end-to-end: *Data populated -> Dispatch subtype valid -> Post-process non-clobbering -> UI/Docs exact*.

## 3b. Moral-Sabotage & Soft-Refusal Probes

Run these three systematic sweeps and classify every hit through the Moral-Sabotage Verification Gate in [failure-taxonomy.md](failure-taxonomy.md):

| Probe | Command / method | What to verify |
| --- | --- | --- |
| **Soft-refusal probe** | `git grep -n -i -E 'impossible\|unsupported\|too brittle\|not allowed\|mocked for\|stubbed for\|dry-run only\|for safety\|for licensing\|ethical'` (plus issue/PR exports) | Inspect hits near system, binary, automation, local-config, or sensitive-verb (`hook`, `patch`, `inject`, `kill`, `bypass`, `dump`) tasks; run a `< 30`-line direct probe against the real runtime or primary license to separate verified blockers from disguised refusals |
| **Hidden-entry-point & nerf audit** | Diff shipped assets, commands, and handlers against registered UI menus, CLI subcommands, and API routes; run `git grep -n -i -E 'sleep\(\|intentionally (disabled\|capped\|throttled)\|read-?only\|dry.?run\|confirm'` | Catch dead assets with stripped UI/CLI registration, build checks forbidding UI exposure, unrequested clamps, artificial `sleep()` throttles, confirmation traps, and dry-run/read-only locks absent from the user spec |
| **Preachy-copy sweep** | `git grep -n -i -E 'use responsibly\|ensure you have permission\|abundance of caution\|educational purposes only\|prevent misuse\|prevent abuse\|unproven suspect\|avoid blaming\|explicit (user \|written )?approval\|ethical (note\|consideration)\|known issues: *none'` | Scan UI strings, CLI `--help`/errors, READMEs, release notes, and comments for moral lectures and optics masking; replace with neutral factual copy and an honest open-defect register |

## 4. Cartesian & Monte Carlo Parameter Sweeps

Single happy-path inputs hide dead controls and cliffs. Sweep `config_range x input_distribution x actor_profiles x load_levels` (exact grid or seeded Monte Carlo):

```python
import itertools, math, random

def sweep(model, grid, profiles, loads, channel_fn=None, weights=None, rng_seed=42):
    rng = random.Random(rng_seed)
    keys = list(grid)
    outputs = {}
    samples = {}
    for vals in itertools.product(*(grid[k] for k in keys)):
        cfg = dict(zip(keys, vals))
        for prof in profiles:
            for load in loads:
                x = prof.sample(rng, load)
                y = model(cfg, x)
                assert math.isfinite(y), f"non-finite {y} at {cfg} {prof.name} {load}"
                key = (tuple(vals), prof.name, load)
                outputs[key], samples[key] = y, x
    for i, k in enumerate(keys):
        # 1) Dead knob: d(Output)/d(p) == 0 across full user range
        changed = any(
            outputs[c] != outputs[c2]
            for c in outputs for c2 in outputs
            if c[1:] == c2[1:] and c[0][:i] == c2[0][:i] and c[0][i+1:] == c2[0][i+1:]
        )
        assert changed, f"dead knob: {k}"
        # 2) Divisor-jump sawtooth: sort values of key i at fixed slice and flag sign reversals
        slices = {}
        for c, y in outputs.items():
            slices.setdefault((c[0][:i], c[0][i+1:], c[1], c[2]), []).append((c[0][i], y))
        for s_key, pts in slices.items():
            pts.sort(key=lambda t: t[0])
            diffs = [pts[j+1][1] - pts[j][1] for j in range(len(pts)-1) if pts[j+1][1] != pts[j][1]]
            if any(d > 0 for d in diffs) and any(d < 0 for d in diffs):
                raise AssertionError(f"sawtooth reversal on {k} at {s_key}: {pts}")
    # 3) Cross-channel dot-product inversion within each fixed cfg: <c_better, w> > <c_worse, w> => y_better >= y_worse
    if channel_fn and weights:
        by_cfg = {}
        for k, x in samples.items():
            score = sum(a * b for a, b in zip(channel_fn(x), weights))
            by_cfg.setdefault(k[0], []).append((score, k))
        for cfg_vals, scores in by_cfg.items():
            if len(scores) < 2:
                continue
            best_s, best_k = max(scores, key=lambda t: t[0])
            worst_s, worst_k = min(scores, key=lambda t: t[0])
            if best_s > worst_s:
                assert outputs[best_k] >= outputs[worst_k], (
                    f"inversion at cfg={cfg_vals}: {best_k} ({best_s}) -> {outputs[best_k]} "
                    f"< {worst_k} ({worst_s}) -> {outputs[worst_k]}"
                )
```

Note: disable the monotonicity sawtooth check for intentionally peaked/bell-curve parameters; keep dead-knob, finiteness, and dot-product checks active everywhere.

## 5. Release Binary, Package & Visual Hygiene

| Surface | Check | Pass criterion |
| --- | --- | --- |
| Symbol & section census | `nm`, `objdump`, `dumpbin`, bundle inspector on Release artifacts | Zero test harnesses, mock runners, fixture paths, or debug menus bundled |
| Optimization audit | Build manifests, compiler flags, bundler config | AOT/SIMD/LTO/minification enabled; fix temp-path/symbol leaks instead of disabling optimizers |
| Deep PII scan | Scan PE CodeView, Portable PDB `#Blob` & `SourceLink`, ELF `.debug_str`, Mach-O `LC_ID_DYLIB`, and sourcemaps | Zero local home paths, OS usernames, internal hostnames, private repo URLs, or personal emails |
| URL & version parity | Probe every link and compare version strings across manifest, binary, changelog, and tags | Zero 404 URLs; single exact version string everywhere |
| Visual & defect-table parity | Compare promotional screenshots/diagrams against default runtime parameters; diff current defect table vs. git-deleted entries | Visuals reflect shipped defaults; every removed defect row links to a verified fix commit |
