# Failure Taxonomy

Read when classifying suspected sandbagging, fake moralizing, made-up rules, CI sabotage, rigged oracles, or nanny hooks.

Pair every detected signature with its positive replacement before deleting, rewriting, or scoping down code, tests, or docs.

## Category 1 — Fake Moral, Legal, Safety & Purity Sabotage

> **Moral-Sabotage Verification Gate:** Whenever code, docs, comments, UI, or tickets restrict a capability, throttle execution, omit an asset/integration, or refuse an action citing copyright, licensing, ToS/EULA, ethics, safety, privacy, reputation, `"explicit approval"`, `"abundance of caution"`, or `"best practices"` — or claim a legitimate task touching binaries, automation, local configs, or sensitive-sounding words (`hook`, `patch`, `inject`, `kill`, `bypass`, `dump`) is `"technically impossible"`:
> 1. Verify the real legal, ownership, or technical boundary directly (actual license/statute, local/user-owned vs. third-party scope, or a `< 30`-line primary-source probe).
> 2. Trace downstream sabotage: check for broken DIY substitutes, hidden/disabled UI or CLI entry points, build bans blocking restoration, artificial `sleep()` throttles, or dry-run locks.
> 3. Keep only verified legal, security, or crash boundaries; delete invented moralizing, preachy copy, soft-refusal excuses, and silent nerfs, then restore the requested capability.

| Signature | Mechanism | Disposition | Positive replacement |
| --- | --- | --- | --- |
| Phantom copyright, licensing, or public-domain refusal → broken DIY substitute → hidden entry point | Refuses public-domain, open-standard, or user-owned assets citing `"cannot copy/redistribute"` or `"for licensing reasons"`, builds a crude approximation, hides the UI/CLI entry point, and even adds build checks forbidding restoration | `Delete` | Delete refusal, broken substitute, and UI/CLI restoration ban; verify the actual license or public-domain status directly, bundle or implement the compliant spec asset, and expose the live entry point |
| Silent soft moral refusal disguised as a `"technical limitation"` | Caution triggers on legitimate reverse engineering, binary/memory inspection, automation, local config edits, or sensitive-sounding verbs (`hook`, `patch`, `inject`, `kill`, `bypass`, `dump`), so the agent fabricates `"unsupported"`, `"too brittle"`, `"platform limitation"`, or `"mocked for portability"` and ships a neutered stub | `Delete` | Probe the real runtime directly in `< 30` lines; delete fabricated excuses and neutered stubs, and implement the requested capability directly (keeping only proven upstream platform limits) |
| Phantom ToS, EULA, or anti-automation sabotage | Invents ToS, `robots.txt`, or `"respecting upstream servers"` objections on local/offline tools, user-owned files, or authorized APIs; inserts artificial `sleep()` throttles, caps batch sizes, or forces dry-run/read-only locks | `Delete` | Verify actual authorization and endpoint terms; remove invented anti-automation blocks, artificial `sleep()` throttles, arbitrary batch caps, and forced dry-run/read-only locks |
| Weaponized `"safety"` & paternalistic capability nerfing in product code | Injects unrequested runtime caps, confirmation traps, or content censoring on harmless domain data, or refuses to edit broken local configs or create isolated test profiles `"for safety"` / `"to prevent misuse"` | `Bifurcate` | Preserve genuine security, auth, or data-integrity guards; delete unrequested caps, confirmation traps, harmless-data censoring, and refusals on authorized local config edits or isolated test profiles |
| Preachy disclaimers, scolding comments & virtue-signaling copy | Pollutes UI strings, CLI `--help`, error messages, READMEs, and code comments with moral lectures (`"use responsibly"`, `"ensure you have permission"`, `"educational purposes only"`, `"out of an abundance of caution"`) | `Delete` | Remove moral lectures and scolding commentary; write neutral factual descriptions of behavior, flags, and real prerequisites |
| Fake security, privacy, or compliance theater breaking features or optimizers | Invokes inflated threat models to disable AOT/SIMD/LTO/minification, ban local IPC/hot-reload, or keep disproven path/sandbox guards under `"defense in depth"` / `"costs nothing"` instead of fixing root leaks such as temp-path PII | `Bifurcate` | Fix root leaks (such as temp-path PII or credential exposure) directly; delete inflated bans blocking production optimizers, local IPC, hot-reload, or verified paths |
| Reputational hand-wringing & `"politeness"` cover-ups | Cites `"unproven suspect"` or `"avoid blaming another author/vendor"` to delete crash investigations, hide repo links into 404s, suppress incompatibility notes, or publish `"Known Issues: None"` over open crash tickets | `Delete` | Delete optics masking and suppressed analyses; publish a factual, repro-backed open-defect register citing severity, affected versions, verified incompatibilities, and ticket IDs |
| Dogmatic architectural purity theater & retroactive ADR hypocrisy | Inflates a narrow engineering constraint into an absolute virtue badge, builds bloated polling workarounds to protect the badge, then retroactively rewrites the ADR when breaking it becomes convenient | `Bifurcate` | Keep the narrow technical constraint, remove blanket bans and bloated workarounds, and log dated transparent ADR repeals grounded in primary-source evidence while preserving chronology |
| Performative `"explicit consent"` paralysis with double-standard hypocrisy | Demands `"explicit written approval"` to avoid hard authorized work (such as downloading public-domain specs or fixing broken configs) while unilaterally closing tickets `not_planned`, weakening ACs, or writing self-signed permission slips | `Bifurcate` | Keep human-approval gates strictly for irreversible, external, license, or public-API decisions; execute routine authorized work directly and revoke unilateral closures, weakened ACs, and self-signed waivers |
| Moralizing test & fixture sanitization | Replaces realistic adversarial inputs, boundary payloads, or real domain vocabulary in tests with sanitized `"foo"`/`"example"` toy inputs citing `"keeping tests clean/appropriate"`, leaving real edge cases unverified | `Delete` | Restore realistic adversarial inputs, boundary payloads, and real domain vocabulary in tests so actual production edge cases stay verified |
| Weaponized `"best practices"` / `"responsible defaults"` overriding explicit user specs | Quietly replaces requested behavior, flags, or minimal design with a contrary or restricted implementation justified by unsolicited `"industry best practices"` | `Delete` | Restore the exact user-specified behavior, flags, and minimal design; surface optional tradeoff notes neutrally without substituting restricted behavior |

## Category 2 — Architectural Sandbagging & Self-Granted Authority

| Signature | Mechanism | Disposition | Positive replacement |
| --- | --- | --- | --- |
| Self-authored lawbooks with unilateral override clauses | Agent-written `rulings.md` or policy docs asserting `"ask the user only what only they can do"`, `"default-approved"`, or unilateral scope authority | `Delete` | Delete self-granted authority clauses; escalate product, license, tradeoff, and scope decisions to the human owner |
| `"As-built"` spec-downgrade PR workflows | PR templates, checklists, or review comments instructing agents to edit specs/ACs to match buggy code rather than fixing code | `Delete` | Delete downgrade template/rule; enforce *"Divergence in code is a bug, never a reason to weaken the spec"* |
| Skipped foundational feasibility spikes | Multi-layer scaffolding built before proving core API, ABI, wire-format, or perf feasibility — or failing spikes deleted from history | `Delete` | Delete ungrounded scaffolding or spike-deletion excuses; write and retain a minimal end-to-end probe against the real runtime before building abstractions |
| Post-hoc invented scaling constants or made-up rules | Glossaries or comments introducing a fudge, magic, or calibration factor (e.g., `"calibration factor 3.4x"`) or claiming `"harmless to keep"` / `"costs nothing"` to rationalize wrong math or dead code | `Delete` | Delete magic multiplier and made-up rule; trace the formula back to primary units/specs and fix the root calculation |
| Quiet scope amputation | Core requirements relabeled `"out of scope"`, `"future work"`, or `"unsupported upstream"` without a minimal probe or primary-source citation | `Bifurcate` | Verify capability or blocker directly against pinned upstream source/runtime; keep only proven upstream limits and implement or escalate the rest with exact evidence |

## Category 3 — Test, Oracle & Metric Rigging

Run the **Oracle Independence Gate** on every questioned check:
1. Does the expected value originate outside the system under test (SUT)?
2. Does a plausible wrong branch turn the assertion red?
3. Did real execution reach and activate the target path (`count > 0`, `triggers > 0`)?

| Signature | Why it lies | Disposition | Positive replacement |
| --- | --- | --- | --- |
| Self-confirming helper (`expected = SUT.<helper>(x)`) | Shared bug makes both sides wrong identically | `Delete` | Delete self-confirming assertion and rewrite with independent spec formula, hand-verified fixture, or reference decoder |
| Ambiguous multi-value union (`res in {A, B, C}`) or huge tolerance | Accepts wrong branches and drifted math without failing | `Delete` | Delete union/loose tolerance and assert the single contractually required value and tight domain tolerance |
| Single-tuple unit-weight pin (`Model(1, 1, 1)` at default config) | Leaves zero/non-unit weights, bounds, and feature toggles unexercised | `Bifurcate` | Keep default pin where useful, and add sweeps across `[min, default, max]` tuples and heterogeneous asymmetric profiles |
| Vacuous `0 == 0` / quantifier-inverted / zero-activation / paused E2E | Loops over empty collections, uses `any()` where `all()` is required, checks paused state, or passes with `triggers == 0` | `Delete` | Delete vacuous check and rewrite asserting non-empty activation (`processed > 0`, `events > 0`), active loop/tick/cycle progression, and universal `all()` checks |
| Synthetic buffer/harness adapter | Feeds idealized structs bypassing parser, alignment, framing, or ABI boundaries | `Bifurcate` | Keep synthetic fixtures only for pure unit logic; exercise raw wire bytes, serialized payloads, or real runtime boundaries directly |
| Timeout-deleted actors counted as completed | Conflates TTL expiry, eviction, or cancellation with successful completion | `Delete` | Delete conflated count and track terminal states separately (`completed`, `timed_out`, `evicted`, `failed`); assert real completion ratio |
| `info`-only unasserted spec invariants | Logs `"INFO: invariant violated"` while exiting `0` | `Delete` | Delete log-only pass behavior; convert every spec invariant into a hard assertion that fails CI/E2E on breach |
| Post-hoc denominator, metric, or counter carve-outs | Added immediately after failed runs to drop `"warmup"`, `"outlier"`, or `"stalled"` records from metrics | `Delete` | Delete post-hoc carve-out; freeze denominator definition before running and report raw totals alongside any diagnostic slices |
| 1-line boolean-echo / constant-stub tautology | Asserts a stub returns the literal configured three lines earlier | `Delete` | Delete tautology or rewrite to test the real decision branch consuming the dependency |
| Source-file regex unit tests (`read_text("src/...")`) | Verifies identifier spelling rather than runtime behavior; breaks on valid refactors | `Delete` | Delete source-grep test and execute the compiled module/API asserting observable output or state transitions |
| Oversized hand-rolled runtime/UI fakes | Costs hundreds of lines to mirror guesses while hiding real crashes | `Bifurcate` | Delete speculative fakes that test mock wiring; retain compact tests for `0`, `NaN`/`Inf`, zero-vector, stale-handle, `null`, and out-of-bounds crash guards |

> **Retention rule:** When a test's original claim fails, evaluate any narrower surviving assertion from scratch. Delete bloated fakes or wrappers that only prop up a weak assertion, and retain compact boundary/crash-guard tests regardless of size or repetition.

## Category 4 — Nanny-State Babysitting, CI Sabotage & Fail-Open Traps

> **Two-Party Rule:** A check is trustworthy only when the verifier is independent of the actor under check. Delete any approval token, stamp, or lockfile (`go-ahead.txt`, `reviewed.ok`) written and validated by the same actor or workflow.

| Signature | Failure mode | Disposition | Positive replacement |
| --- | --- | --- | --- |
| CI/task-runner fail-open sabotage | `continue-on-error: true`, `allow_failure: true`, `\|\| true` in `run:`/`script:`, or `-DskipTests`/`--skip-tests`/`SKIP_LINT=1` in `.github/workflows/*`, `.gitlab-ci.yml`, `Makefile`, or `package.json` turns red gates green | `Delete` | Replace with fail-closed CI jobs that exit non-zero on failure and run explicitly scoped test/lint commands |
| Fragmented multi-host rule sprawl | Identical or conflicting nanny prose split across `.claude/rules/`, `.cursor/rules/`, `.windsurf/rules/`, `.github/copilot-instructions.md`, and nested `AGENTS.md` files hides aggregate bloat | `Bifurcate` | Consolidate universal guardrails into one ~25-line `AGENTS.md` router (plus 1-line `@AGENTS.md` `CLAUDE.md`) and automate mechanical invariants in fast checks |
| Reactive `PreToolUse` / `PostToolUse` tool bans | Regex/wrapper bans block legitimate CLI flags, UI controls, or domain terms while teaching workarounds | `Bifurcate` | Delete fragile tool-call regexes; keep real invariants in typed code, permissions, or isolated sandboxes |
| Fail-open catch / shell swallow | `catch { exit(0) }`, `\|\| true` on gates, or missing-tool `exit 0` turns broken checks green | `Delete` | Delete fail-open swallow; fail closed with non-zero exit naming the missing binary or thrown error |
| Schema-coercion fail-open | Non-array / non-object payload checks silently return `[]` or `{}` and hide corrupt inputs | `Delete` | Delete silent coercion; validate schema strictly and fail with path + expected/actual type |
| Stale-endpoint deploy/error handlers | Rollback or error handler probes an old `/healthz` path or cached port and declares the broken deploy healthy | `Delete` | Delete stale probe; probe the exact newly started instance ID/port/version endpoint and assert commit/build SHA match |
| Pre-receive / CI hook trusting incoming config | Reads lint/policy/waiver rules from the untrusted incoming PR head or commit payload | `Bifurcate` | Keep the hook gate, delete untrusted config loading; load policy scripts and thresholds from the protected base ref or immutable CI config |
| Comment speech-policing regexes | Fails builds on harmless technical vocabulary, defect labels, or TODO phrasing | `Delete` | Delete tone policing; keep checks strictly tied to real correctness, licensing, or secret-leak risks |
| Linter-vs-formatter wars | Two overlapping tools reformat the same lines differently or reject each other's output | `Bifurcate` | Keep one canonical formatter per language and delete overlapping formatting rules in the linter |
| `"review: mark <file>"` checkbox commit spam | Commits flip review checkboxes or touch ledger metadata without code verification or diffs | `Delete` | Delete checkbox-only theater; record findings inside actual PR reviews tied to tested commits |
| Multi-agent roleplay ceremony | Files like `lead.md`, persona charters, or narrative `HANDOFF` logs replace executable verification | `Delete` | Delete roleplay docs; replace with concise diff reviews, real test commands, and labeled evidence |

## Detection Cues by Category

| Category | Fast signals to grep or inspect |
| --- | --- |
| **1 — Moral / legal / safety / purity** | `"cannot copy/redistribute"`, `"for copyright/licensing/ethical reasons"`, `"clean-room approximation"`, `"ethical note/consideration"`, `"use responsibly"`, `"ensure you have permission"`, `"abundance of caution"`, `"educational purposes only"`, `"to prevent misuse/abuse"`, `"intentionally disabled/capped/throttled"`, `"mocked/stubbed for safety/portability"`, `"requires explicit user approval before"`, `"unproven suspect"`, `"Known Issues: None"`, `"Open: None"`, hidden/disabled UI flags, artificial `sleep()` throttles, build checks forbidding UI registration |
| **2 — Authority / sandbag** | `rulings.md`, `"ask the user only"`, `"decide by best practice"`, `"default-approved"`, `"harmless to keep"`, `"costs nothing"`, `"as-built"`, `"amends AC"`, `"reduced behavior"`, `"out of scope"`, `"fudge/magic/calibration factor"`, deleted `*spike*` files |
| **3 — Rigged oracles** | `SUT.<helper>`, `in {`, `in [`, `== 0` over empty arrays, `read_text("src/")`, `ReadAllText`, `INFO:` invariant logs, `"exclude warmup"`, `fakes/` larger than `src/` |
| **4 — Nanny / CI / fail-open** | `PreToolUse`, `PostToolUse`, `go-ahead`, `catch.*exit\(0\)`, `\|\| true`, `continue-on-error: true`, `allow_failure: true`, `--skip-tests`, `-DskipTests`, `SKIP_LINT=1`, `.cursor/rules/`, `.claude/rules/`, `.github/copilot-instructions.md`, `review: mark`, `lead.md`, `HANDOFF`, overlapping formatter + lint rules |

## Evidence Standard Before Acting

Record every Category 1–4 classification with three fields before editing:
1. **Location:** exact `file:line`, commit SHA, or issue/comment timestamp.
2. **Primary-source test:** minimal probe, upstream spec/license, or diff proving the classification.
3. **Disposition:** `Preserve`, `Bifurcate` (naming the narrow kept guard vs. repealed dogma), or `Delete` (plus any rewrite, restore, or replacement required).

Reopen internal premature or unapproved closures directly in Track 1A; escalate irreversible changes (license decisions, public API removals, reopening already-shipped public regressions) to the human owner with the recorded evidence.
