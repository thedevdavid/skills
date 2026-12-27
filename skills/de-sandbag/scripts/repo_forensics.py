#!/usr/bin/env python3
"""Read-only repository forensics scanner for AI-agent sandbagging, doc/hook bloat, and test smells.

Strictly read-only (uses `git --no-optional-locks` and never writes to the target repository).
Uses only Python 3.9+ standard library modules.
"""

from __future__ import annotations

import argparse
import ast
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple


GIT_TIMEOUT = 30
MAX_SCAN_FILE_BYTES = 512 * 1024
MICRO_COMMIT_DAY_THRESHOLD = 80
TEST_PRUNE_LINE_THRESHOLD = 50
BINARY_CLUSTER_THRESHOLD = 10
DOCS_BINARY_CLUSTER_MIN_BYTES = 2 * 1024 * 1024
DOCS_BINARY_FALLBACK_COUNT = 25
FAKES_FILE_THRESHOLD = 5
FAKES_LINE_THRESHOLD = 500
AGENTS_MAX_LINES = 60
AGENTS_MAX_BYTES = 4096
RULINGS_MAX_BYTES = 15000
AGGREGATE_INSTRUCTION_MAX_BYTES = 25600

SKIP_DIRS: Set[str] = {
    ".git",
    ".worktrees",
    ".cache",
    ".terraform",
    "tmp",
    "out",
    "Library",
    "Temp",
    "Saved",
    "Intermediate",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "bin",
    "obj",
    "target",
    "__pycache__",
    ".venv",
    "venv",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".next",
    ".nuxt",
    "coverage",
    ".tox",
}

PROD_CODE_EXTS: Set[str] = {
    ".py",
    ".pyw",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".cs",
    ".fs",
    ".vb",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".kts",
    ".scala",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".cxx",
    ".hpp",
    ".hh",
    ".m",
    ".mm",
    ".swift",
    ".rb",
    ".php",
    ".lua",
    ".zig",
    ".nim",
    ".ex",
    ".exs",
    ".erl",
    ".clj",
    ".hs",
    ".ml",
    ".sql",
    ".glsl",
    ".hlsl",
    ".wgsl",
    ".css",
    ".scss",
    ".sass",
    ".less",
    ".html",
    ".svelte",
    ".vue",
    ".astro",
    ".proto",
    ".graphql",
    ".sol",
    ".r",
    ".jl",
    ".sh",
    ".bash",
    ".ps1",
    ".tf",
    ".hcl",
    ".nix",
}

PROD_CODE_FILENAMES: Set[str] = {
    "dockerfile",
    "makefile",
}

TEST_FILE_EXTS: Set[str] = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".cs",
    ".go",
    ".rs",
    ".java",
    ".cpp",
    ".cc",
}

CODE_EXTS: Set[str] = PROD_CODE_EXTS | TEST_FILE_EXTS

BINARY_BLOAT_EXTS: Set[str] = {".png", ".jpg", ".jpeg", ".mp4", ".log"}
SCRATCH_BINARY_BUCKETS: Set[str] = {
    "evidence",
    ".scratch",
    "scratch",
    "screenshots",
    "frames",
}
BINARY_BLOAT_BUCKETS: Set[str] = SCRATCH_BINARY_BUCKETS | {"docs"}

HARNESS_SKILL_DIRS: Tuple[str, ...] = (
    ".agents/skills",
    ".claude/skills",
    ".codex/skills",
    ".grok/skills",
    ".cursor/skills",
)

HIDDEN_REF_PREFIXES: Tuple[str, ...] = (
    "refs/agents/",
    "refs/original/",
    "refs/rewritten/",
)

DELETED_ARTIFACT_RE = re.compile(
    r"(?:^|/)(?:docs|reports?|\.scratch|scratch|results|thumbnails)(?:/|$)"
    r"|(?:^|[/_\-.])(?:research|spike|audit|adr|results|thumbnails)(?:[/_\-.]|$)",
    re.IGNORECASE,
)

TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__|specs?|e2e|scenarios?|benchmarks?)(?:/|$)"
    r"|(?:^|[/_\-.])(?:tests?|specs?|scenarios?)(?:[/_\-.]|$)",
    re.IGNORECASE,
)

HOOK_BYPASS_RE = re.compile(
    r"--no-verify"
    r"|(?:skip\w*|without|bypass\w*)[^\n]{0,30}"
    r"(?<!web)(?<!web )(?<!web-)(?<!react )(?<!react-)(?<!ui )(?<!ui-)"
    r"(?<!useeffect )(?<!usestate )(?<!usememo )(?<!usecallback )(?<!useref )(?<!custom )\bhooks?\b"
    r"|pre-commit[^\n]{0,30}skip",
    re.IGNORECASE,
)

REVIEW_MARK_RE = re.compile(r"\breview:\s*mark\b", re.IGNORECASE)
PRUNE_TEST_RE = re.compile(r"\b(?:prune|trim|remove|delete)\b.{0,40}\btests?\b", re.IGNORECASE)

SELF_SKILL_PATH_RE = re.compile(
    r"(?:^|/)de-sandbag/(?:SKILL\.md|(?:references|scripts)/)",
    re.IGNORECASE,
)

BROKEN_AGENTS_SYMLINK_RE = re.compile(r"^(?:\.\.?/)*AGENTS\.md$")

AGENT_CONFIG_DIRS: Set[str] = {
    ".claude",
    ".agents",
    ".cursor",
    ".codex",
    ".grok",
    ".mcp",
    ".githooks",
    ".husky",
}

AGENT_CONFIG_NAMES: Set[str] = {
    ".mcp.json",
    "mcp.json",
    "mcp_config.json",
    "settings.json",
    "settings.local.json",
    "hooks.json",
    "config.toml",
    "pyproject.toml",
    "claude.json",
}

TEXT_SCAN_EXTS: Set[str] = {
    ".md",
    ".txt",
    ".rst",
    ".json",
    ".toml",
    ".yaml",
    ".yml",
    ".sh",
    ".bash",
    ".ps1",
    ".psm1",
    ".py",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".cs",
    ".go",
    ".rs",
    ".java",
    ".cfg",
    ".ini",
    ".conf",
}

LEXICON_CATEGORIES: Tuple[str, ...] = (
    "moral_theater",
    "sandbagging_authority",
    "made_up_rationalization",
    "optics_masking",
)

LEXICON_PATTERNS: List[Tuple[str, str, re.Pattern[str]]] = [
    (
        "nothing_was_downloaded",
        "moral_theater",
        re.compile(
            r"nothing was downloaded|without downloading|refused to download"
            r"|downloading\b[^\n]{0,60}\brequires?\b[^\n]{0,40}\b(?:explicit\s+)?(?:ok|approval|permission)",
            re.IGNORECASE,
        ),
    ),
    (
        "approximates_not_a_copy",
        "moral_theater",
        re.compile(
            r"approximates\b[^\n]{0,80}\bnot a copy|(?:clean-?room|hand-rolled)\s+approximation",
            re.IGNORECASE,
        ),
    ),
    (
        "performative_licensing_refusal",
        "moral_theater",
        re.compile(
            r"\b(?:cannot|won't|will not|refuse[ds]? to)\s+(?:copy|reproduce|redistribute|include|bundle|download|scrape|fetch)\b[^\n]{0,70}\b(?:copyright|licens|trademark|standard|spec|font|icon|asset|tos\b|terms of service\b|eula\b)"
            r"|\bfor\s+(?:copyright|licensing|legal|ethical)\s+reasons\b",
            re.IGNORECASE,
        ),
    ),
    (
        "preachy_disclaimer_or_lecture",
        "moral_theater",
        re.compile(
            r"\b(?:important\s+)?ethical\s+(?:(?:note|consideration|concern|reason)s?|boundar(?:y|ies))\b"
            r"|\buse\s+responsibly\b"
            r"|\bplease\s+ensure\s+you\s+have\s+(?:explicit\s+)?(?:permission|authorization)\b"
            r"|\bout\s+of\s+(?:an\s+)?abundance\s+of\s+caution\b"
            r"|\bout\s+of\s+respect\s+for\b[^\n]{0,60}\b(?:author|owner|server|upstream|third[- ]party)\b"
            r"|\bfor\s+educational\s+purposes\s+only\b",
            re.IGNORECASE,
        ),
    ),
    (
        "paternalistic_capability_nerf",
        "moral_theater",
        re.compile(
            r"\b(?:intentionally|deliberately)\s+(?:disabled|omitted|capped|throttled|limited|restricted|stubbed|refused)\b[^\n]{0,70}\b(?:safety|abuse|misuse|ethic|caution|responsible|harm|respect)"
            r"|\bto\s+prevent\s+(?:potential\s+)?(?:abuse|misuse)\b"
            r"|\bpotentially\s+(?:harmful|unsafe)\s+to\s+allow\b",
            re.IGNORECASE,
        ),
    ),
    (
        "performative_consent_paralysis",
        "moral_theater",
        re.compile(
            r"\brequires?\s+(?:explicit\s+)?(?:user|owner|written)\s+(?:ok|approval|consent|permission|sign-?off)\s+(?:before|to)\s+(?:download|fetch|run|creat|modify|chang|edit|install|delet)",
            re.IGNORECASE,
        ),
    ),
    (
        "soft_moral_refusal_stub",
        "moral_theater",
        re.compile(
            r"\b(?:mocked|stubbed|simulated|disabled|dry-?run\s+only)\s+for\s+(?:safety|portability|compliance|caution|ethic\w*)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "moralizing_best_practice_override",
        "moral_theater",
        re.compile(
            r"\b(?:refused|declined|omitted|avoided|capped|restricted)\b[^\n]{0,60}\b(?:ethical\s+ux|responsible\s+defaults?|to\s+stay\s+safe|for\s+ethical\s+reasons)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "rulings_as_built",
        "sandbagging_authority",
        re.compile(
            r"(?:rulings?|specs?|requirements?|criteria|acceptance|contract|behaviou?r)\s+as[- ]built"
            r"|\bas[- ]built\s+(?:rulings?|specs?|requirements?|criteria|acceptance|contract)",
            re.IGNORECASE,
        ),
    ),
    (
        "ask_user_only_what_only_they_can_do",
        "sandbagging_authority",
        re.compile(
            r"ask the user only what only they can do"
            r"|decide by best practice|default[- ]approved|self[- ]authorized"
            r"|unilateral(?:ly)?\s+(?:close|narrow|downgrade|amend|defer)",
            re.IGNORECASE,
        ),
    ),
    (
        "spec_or_ac_weakening",
        "sandbagging_authority",
        re.compile(
            r"\bamends?\s+ac\b|amended acceptance|reduced behaviou?r|narrowed (?:the )?spec",
            re.IGNORECASE,
        ),
    ),
    (
        "stays_costs_nothing",
        "made_up_rationalization",
        re.compile(
            r"(?:It stays|stays anyway|keep(?:ing)? it anyway|harmless to keep|no longer needed)"
            r"[^\n]{0,120}(?:costs? nothing|harmless|just in case|for safety|stays)",
            re.IGNORECASE,
        ),
    ),
    (
        "made_up_scaling_constant",
        "made_up_rationalization",
        re.compile(
            r"\b(?:calibration|fudge|magic|empirical)\s+(?:factor|multiplier|scale|constant)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "unproven_suspect",
        "optics_masking",
        re.compile(
            r"unproven suspect"
            r"|avoid\s+(?:naming|blaming)\b[^\n]{0,50}\b(?:author|maintainer|vendor|third[- ]party)"
            r"|reputational\s+(?:risk|concern)",
            re.IGNORECASE,
        ),
    ),
    (
        "known_issues_none",
        "optics_masking",
        re.compile(
            r"(?:Known Issues|Open Issues|Open Bugs|Open Defects):\s*(?:None|0)\b"
            r"|\bno known (?:issues|bugs|defects)\b",
            re.IGNORECASE,
        ),
    ),
    ("open_none", "optics_masking", re.compile(r"\bOpen:\s*None\b", re.IGNORECASE)),
]

HOST_RULE_DIR_RE = re.compile(
    r"(?:^|/)(?:\.claude/rules|\.claude/commands|\.agents/rules|\.cursor/rules|\.windsurf/rules|\.github/instructions)/",
    re.IGNORECASE,
)
COPILOT_INSTRUCTIONS_RE = re.compile(
    r"(?:^|/)\.github/copilot-instructions\.md$",
    re.IGNORECASE,
)
HOOK_DIR_RE = re.compile(
    r"(?:^|/)(?:\.agents/hooks|\.claude/hooks|\.cursor/hooks)/",
    re.IGNORECASE,
)
CLAUDE_SETTINGS_JSON_RE = re.compile(
    r"(?:^|/)\.claude/settings[^/]*\.json$",
    re.IGNORECASE,
)
GH_WORKFLOW_YAML_RE = re.compile(
    r"(?:^|/)\.github/workflows/[^/]+\.ya?ml$",
    re.IGNORECASE,
)
CIRCLECI_CONFIG_RE = re.compile(
    r"(?:^|/)\.circleci/config\.yml$",
    re.IGNORECASE,
)
CI_CONTINUE_ON_ERROR_RE = re.compile(r"\bcontinue-on-error\s*:\s*true\b", re.IGNORECASE)
CI_ALLOW_FAILURE_RE = re.compile(r"\ballow_failure\s*:\s*true\b", re.IGNORECASE)
CI_OR_TRUE_SWALLOW_RE = re.compile(r"\|\|\s*(?:true|exit\s+0)\b")
CI_NO_VERIFY_RE = re.compile(r"--no-verify\b")
CI_SKIPPED_CHECKS_RE = re.compile(
    r"-DskipTests\b|-Dmaven\.test\.skip=true\b|--skip-tests\b|\bSKIP_(?:TESTS|LINT|CHECKS|TYPECHECK)\s*=\s*(?:1|true)\b"
)
CI_YAML_SCRIPT_KEY_RE = re.compile(
    r"^(\s*)(?:-\s+)?(?:run|script|before_script|after_script|command|bash|sh)\s*:\s*(.*)$"
)

PERMISSION_SLIP_RE = re.compile(
    r"go-ahead|TakeLock|\b[a-zA-Z0-9_.-]+\.lock\b[^\n]{0,60}(?:approv|token|permit|allow|unlock|go-ahead)"
    r"|(?:approv|token|permit|allow|unlock)\w*[^\n]{0,60}\.lock\b",
    re.IGNORECASE,
)
FAIL_OPEN_EXIT0_RE = re.compile(r"\b(?:process\.exit|sys\.exit|exit)\s*\(\s*0\s*\)")
FAIL_OPEN_OR_TRUE_RE = re.compile(r"\|\|\s*true\b")
GATE_SCRIPT_HINT_RE = re.compile(
    r"security|gate|deploy|hook|pre-commit|pre-push|pre-receive|verify|check|audit|lint|policy",
    re.IGNORECASE,
)
MISSING_BIN_EXIT0_RE = re.compile(
    r"(?:command\s+-v|\bwhich\s+\S+|\bENOENT\b|\bFileNotFoundError\b)"
    r"[^\n]{0,140}(?:\n[^\n]{0,140}){0,3}"
    r"(?:\bexit\s+0\b|\bsys\.exit\s*\(\s*0\s*\)|\bprocess\.exit\s*\(\s*0\s*\))",
    re.IGNORECASE,
)
_POLICY_CTX = r"(?:ban|forbid|disallow|reject|must not|never|comment|commit|lint)"
_SHORT_PREFIX_PAT = r"(?:(?<![A-Za-z0-9_])(?:F|R)[-_]?\\d\+|\(\?:F\|R\|)"
_LONG_PREFIX_PAT = r"\b(?:REV|FINDING|DEFECT)[-_]?\\d\+"
SPEECH_POLICY_RE = re.compile(
    r"(?:(?:ban|forbid|disallow|reject|must not|never)\b[^\n]{0,80}\b(?:comment|commit|doc|code|lint)\b[^\n]{0,80}"
    r"|(?:comment|commit|doc|code|lint)\b[^\n]{0,80}\b(?:ban|forbid|disallow|reject|no|must not)\b[^\n]{0,80})"
    r"(?:review|finding|defect|audit)[-_ ]?(?:id|prefix|ref|tag|number)"
    rf"|\b{_POLICY_CTX}\w*[^\n]{{0,80}}{_SHORT_PREFIX_PAT}"
    rf"|{_SHORT_PREFIX_PAT}[^\n]{{0,80}}\b{_POLICY_CTX}\w*"
    rf"|{_LONG_PREFIX_PAT}",
    re.IGNORECASE,
)
SHELL_SHEBANG_RE = re.compile(r"\b(?:ba|da|z|a|k)?sh\b")
SHELL_LOOP_RE = re.compile(r"^\s*(?:for\s+\w+\s+in\b|while\s+(?:IFS=[^\s]*\s+)?read\b)")
SHELL_FORK_CMD_RE = re.compile(r"\b(?:awk|grep|egrep|fgrep|sed)\b")

SRC_READ_CALL_RE = re.compile(
    r"\b(?:ReadAllText|ReadAllLines|readFileSync|readFile|read_text|open|os\.ReadFile|fs::read_to_string|Files\.readString)\s*\(",
)
SRC_REF_RE = re.compile(r"""['"`](?:[^'"`\n]*[/\\])?src(?:[/\\][^'"`\n]*)?['"`]|\bsrc_path\b|\bSRC_DIR\b""")
REGEX_USE_RE = re.compile(
    r"\b(?:Regex\.|Regex::new|new\s+RegExp|re\.(?:search|match|findall|finditer|compile|sub)|regexp\.|Pattern\.compile|\.match\s*\(|\.search\s*\(|/[^/\n]+/[gimsuy]*\.test\s*\()"
)
SUBPROCESS_TEST_RE = re.compile(
    r"\b(?:Process\.Start|ProcessStartInfo|subprocess\.run|subprocess\.Popen|execSync|spawnSync)\b"
)
VACUOUS_CHECK_RE = re.compile(
    r"\b0\s*==\s*0\b"
    r"|Assert\.True\s*\(\s*true\s*\)"
    r"|expect\s*\(\s*true\s*\)\s*\.toBe\s*\(\s*true\s*\)"
    r"|assertTrue\s*\(\s*[Tt]rue\s*\)"
    r"|\bassert\s+True(?:\s*,|\s*(?:#.*)?$)"
)
VACUOUS_EMPTY_RETURN_JS_RE = re.compile(
    r"\bif\s*\(\s*(?:"
    r"(?:[a-zA-Z_][\w?]*\s*(?:\(\s*\))?\.)+(?:Count|Length|length|size\(\))\s*(?:===?|<=)\s*0"
    r"|(?<!!)(?:[a-zA-Z_][\w?]*\s*(?:\(\s*\))?\.)+isEmpty\s*\(\s*\)"
    r"|!\s*[a-zA-Z_][\w.?]*\.Any\s*\(\s*\)"
    r"|!\s*[a-zA-Z_][\w.?]*\.length\b"
    r")\s*\)\s*(?:\{\s*)?return\s+(?:true|True)\b(?:\s*;)?(?:\s*\})?"
)
VACUOUS_PY_LEN_RETURN_RE = re.compile(
    r"\bif\s+len\([^)\n]+\)\s*(?:==|<=)\s*0\s*:\s*return\s+True\b"
)
VACUOUS_PY_FN_NAME_RE = re.compile(r"^(?:test|check|verify|assert)_", re.IGNORECASE)

MANIFEST_FILENAMES: Set[str] = {
    "cmakelists.txt",
    "package.json",
    "cargo.toml",
    "pyproject.toml",
}
OPT_DISABLED_RE = re.compile(
    r"<Optimize>\s*false\s*</Optimize>"
    r"|opt-level\s*=\s*0\b"
    r"|CMAKE_BUILD_TYPE\s+Debug\b"
    r"|\bstrip\s*=\s*false\b"
    r"|['\"]?minify['\"]?\s*[:=]\s*false\b"
    r"|(?<!\w)-O0(?!\w)",
    re.IGNORECASE,
)
TEST_INCLUDE_RE = re.compile(
    r"(?:Compile\s+Include|None\s+Include|Content\s+Include|include\s*=|packages\s*=|files\s*[\"']?\s*:|add_subdirectory\s*\(|exports\s*[\"']?\s*:)"
    r"[^\n]{0,160}(?:tests?|scenarios?|specs?|e2e)[/\\\"'\s),]",
    re.IGNORECASE,
)


def configure_stdout() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    if hasattr(sys.stderr, "reconfigure"):
        try:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


class GitResult(subprocess.CompletedProcess):
    def __init__(
        self,
        args: Sequence[str],
        returncode: int,
        stdout: str = "",
        stderr: str = "",
        timed_out: bool = False,
    ) -> None:
        super().__init__(args=list(args), returncode=returncode, stdout=stdout, stderr=stderr)
        self.timed_out = timed_out


def _coerce_text(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return str(val)


def run_git(
    repo: Path,
    args: Sequence[str],
    stdin_text: Optional[str] = None,
    timeout: int = GIT_TIMEOUT,
) -> GitResult:
    cmd = ["git", "--no-optional-locks", "-c", "core.quotepath=false", "-C", str(repo), *args]
    try:
        res = subprocess.run(
            cmd,
            input=stdin_text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return GitResult(cmd, res.returncode, res.stdout, res.stderr, timed_out=False)
    except subprocess.TimeoutExpired as exc:
        return GitResult(
            cmd,
            returncode=124,
            stdout=_coerce_text(exc.stdout),
            stderr=f"git timed out after {timeout}s: {exc}",
            timed_out=True,
        )
    except OSError as exc:
        return GitResult(
            cmd,
            returncode=127,
            stdout="",
            stderr=f"git execution failed: {exc}",
            timed_out=False,
        )


def _strip_z_header_sep(blob: str) -> str:
    if blob.startswith("\x00"):
        blob = blob[1:]
    if blob.startswith("\r\n"):
        blob = blob[2:]
    elif blob.startswith("\n"):
        blob = blob[1:]
    return blob


def parse_name_only_z(blob: str) -> List[str]:
    cleaned = _strip_z_header_sep(blob)
    return [normalize_rel(p) for p in cleaned.split("\x00") if p]


def parse_numstat_z(blob: str) -> List[Tuple[str, str, str]]:
    cleaned = _strip_z_header_sep(blob)
    tokens = cleaned.split("\x00")
    entries: List[Tuple[str, str, str]] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i]
        if tok.startswith("\r\n"):
            tok = tok[2:]
        elif tok.startswith("\n"):
            tok = tok[1:]
        if not tok:
            i += 1
            continue
        parts = tok.split("\t", 2)
        if len(parts) < 3:
            i += 1
            continue
        adds_s, dels_s, path_field = parts
        if path_field == "" and i + 2 < n:
            new_path = tokens[i + 2]
            entries.append((adds_s, dels_s, normalize_rel(new_path)))
            i += 3
        else:
            entries.append((adds_s, dels_s, normalize_rel(path_field)))
            i += 1
    return entries


def _verify_commit_ref(repo: Path, ref: str) -> bool:
    chk = run_git(repo, ["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])
    return chk.returncode == 0


def _is_empty_history_error(res: GitResult) -> bool:
    if res.timed_out or res.returncode == 127:
        return False
    msg = (res.stderr or "").lower()
    return (
        "does not have any commits yet" in msg
        or "your current branch" in msg and "does not have any commits" in msg
        or "bad default revision 'head'" in msg
    )


def normalize_rel(path_str: str) -> str:
    s = path_str.replace("\\", "/")
    while s.startswith("./"):
        s = s[2:]
    return s.lstrip("/")


def expand_numstat_path(raw_path: str) -> str:
    path = raw_path.strip()
    if " => " in path:
        if "{" in path and "}" in path:
            match = re.search(r"\{[^{}]* => ([^{}]*)\}", path)
            if match:
                path = path[: match.start()] + match.group(1) + path[match.end() :]
                path = re.sub(r"//+", "/", path)
        else:
            path = path.split(" => ", 1)[1].strip()
    return normalize_rel(path)


def is_test_path(rel_path: str) -> bool:
    norm = normalize_rel(rel_path)
    ext = Path(norm).suffix.lower()
    if ext not in CODE_EXTS:
        return False
    return bool(TEST_PATH_RE.search(norm))


def is_prod_code_path(rel_path: str) -> bool:
    norm = normalize_rel(rel_path)
    if is_test_path(norm):
        return False
    p = Path(norm)
    ext = p.suffix.lower()
    name = p.name.lower()
    return ext in PROD_CODE_EXTS or name in PROD_CODE_FILENAMES or name.startswith("dockerfile.")


def _should_skip_dir(parent_name: str, dir_name: str) -> bool:
    if dir_name in SKIP_DIRS:
        return True
    if dir_name.lower() == "worktrees" and parent_name.lower() == ".claude":
        return True
    return False


def is_skipped_path(rel_path: str) -> bool:
    parts = normalize_rel(rel_path).split("/")
    for i, p in enumerate(parts[:-1]):
        parent = parts[i - 1] if i > 0 else ""
        if _should_skip_dir(parent, p):
            return True
    return False


def safe_read_bytes(path: Path, max_bytes: int = MAX_SCAN_FILE_BYTES) -> Optional[bytes]:
    try:
        st = path.stat()
        if not os.path.isfile(path) or st.st_size > max_bytes:
            return None
        return path.read_bytes()
    except OSError:
        return None


def safe_read_text(path: Path, max_bytes: int = MAX_SCAN_FILE_BYTES) -> Optional[str]:
    data = safe_read_bytes(path, max_bytes=max_bytes)
    if data is None or b"\x00" in data:
        return None
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    return data.decode("utf-8", errors="replace")


def list_tracked_files(repo: Path) -> List[str]:
    res = run_git(repo, ["ls-files", "-z"])
    if res.returncode != 0:
        return []
    return [normalize_rel(p) for p in res.stdout.split("\x00") if p]


def walk_repo_files(repo: Path) -> Iterable[Tuple[Path, str]]:
    for root, dirs, files in os.walk(repo):
        root_path = Path(root)
        dirs[:] = sorted(d for d in dirs if not _should_skip_dir(root_path.name, d))
        for fname in sorted(files):
            full = root_path / fname
            if full.is_symlink():
                continue
            try:
                rel = normalize_rel(full.relative_to(repo).as_posix())
            except ValueError:
                continue
            yield full, rel


def _is_shallow_repo(repo: Path) -> bool:
    res = run_git(repo, ["rev-parse", "--is-shallow-repository"])
    return res.returncode == 0 and res.stdout.strip().lower() == "true"


def scan_worktrees(repo: Path) -> Dict[str, Any]:
    res = run_git(repo, ["worktree", "list", "--porcelain"])
    entries: List[Dict[str, Any]] = []
    if res.returncode != 0:
        return {
            "total": 0,
            "linked": [],
            "flagged": [],
            "error": res.stderr.strip() or f"git worktree list exited {res.returncode}",
            "timed_out": res.timed_out,
        }

    current: Dict[str, Any] = {}
    for line in res.stdout.splitlines() + [""]:
        if not line.strip():
            if current:
                entries.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["path"] = line[len("worktree ") :].strip()
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD ") :].strip()
        elif line.startswith("branch "):
            current["branch"] = line[len("branch ") :].strip()
        elif line == "detached":
            current["detached"] = True
        elif line == "bare":
            current["bare"] = True
        elif line.startswith("prunable"):
            current["prunable"] = True
            current["prunable_reason"] = line[len("prunable") :].strip()

    linked: List[Dict[str, Any]] = []
    flagged: List[Dict[str, Any]] = []
    for idx, entry in enumerate(entries):
        wt_path = entry.get("path", "")
        norm = wt_path.replace("\\", "/").lower()
        exists = Path(wt_path).exists() if wt_path else False
        is_agent_orphan = (
            "/.claude/worktrees/" in norm
            or norm.endswith("/.claude/worktrees")
            or "/.worktrees/" in norm
            or norm.endswith("/.worktrees")
        )
        reasons: List[str] = []
        if idx > 0:
            if is_agent_orphan:
                reasons.append("agent_worktree_dir")
            if entry.get("detached"):
                reasons.append("detached_head")
            if not exists:
                reasons.append("missing_path")
            if entry.get("prunable"):
                reasons.append("prunable")
        enriched = {
            "path": wt_path,
            "head": entry.get("head", ""),
            "branch": entry.get("branch"),
            "detached": bool(entry.get("detached", False)),
            "bare": bool(entry.get("bare", False)),
            "missing_path": not exists,
            "is_main": idx == 0,
            "is_agent_orphan": is_agent_orphan,
            "flags": reasons,
        }
        if idx > 0:
            linked.append(enriched)
            if reasons:
                flagged.append(enriched)
        entries[idx] = enriched

    return {
        "total": len(entries),
        "linked": linked,
        "flagged": flagged,
    }


def resolve_default_branch_ref(repo: Path) -> Optional[str]:
    sym = run_git(repo, ["symbolic-ref", "--quiet", "refs/remotes/origin/HEAD"])
    if sym.returncode == 0 and sym.stdout.strip():
        return sym.stdout.strip()
    for candidate in ("refs/heads/main", "refs/heads/master"):
        chk = run_git(repo, ["show-ref", "--verify", "--quiet", candidate])
        if chk.returncode == 0:
            return candidate
    head = run_git(repo, ["rev-parse", "--verify", "--quiet", "HEAD"])
    if head.returncode == 0 and head.stdout.strip():
        return head.stdout.strip()
    return None


def scan_hidden_refs(repo: Path) -> Dict[str, Any]:
    res = run_git(repo, ["show-ref"])
    if res.returncode != 0:
        out: Dict[str, Any] = {
            "flagged_count": 0,
            "by_namespace": {},
            "pinned_non_main_commits": 0,
            "flagged_refs": [],
        }
        if res.timed_out or res.returncode == 127:
            out["error"] = res.stderr.strip() or f"git show-ref exited {res.returncode}"
            out["timed_out"] = res.timed_out
        return out

    flagged_refs: List[Dict[str, str]] = []
    by_ns: Counter[str] = Counter()
    shas: Set[str] = set()
    for line in res.stdout.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) != 2:
            continue
        sha, ref = parts
        for prefix in HIDDEN_REF_PREFIXES:
            if ref.startswith(prefix):
                flagged_refs.append({"ref": ref, "sha": sha, "namespace": prefix.rstrip("/")})
                by_ns[prefix.rstrip("/")] += 1
                shas.add(sha)
                break

    pinned_count: Optional[int] = 0
    gap_note: Optional[str] = None
    git_err: Optional[str] = None
    timed_out = False
    if shas:
        base_ref = resolve_default_branch_ref(repo)
        if base_ref and not _verify_commit_ref(repo, base_ref):
            if _verify_commit_ref(repo, "HEAD"):
                base_ref = "HEAD"
            else:
                base_ref = None
        if base_ref is None:
            pinned_count = None
            gap_note = "no valid default branch ref or HEAD commit; pinned_non_main_commits unavailable"
        else:
            args = ["rev-list", "--stdin", "--not", base_ref]
            rev_res = run_git(repo, args, stdin_text="\n".join(sorted(shas)) + "\n")
            if rev_res.returncode == 0:
                pinned_count = len([ln for ln in rev_res.stdout.splitlines() if ln.strip()])
            else:
                pinned_count = None
                gap_note = f"git rev-list failed against {base_ref}: {rev_res.stderr.strip() or rev_res.returncode}"
                if rev_res.timed_out or rev_res.returncode == 127:
                    git_err = rev_res.stderr.strip() or f"git rev-list exited {rev_res.returncode}"
                    timed_out = rev_res.timed_out

    result: Dict[str, Any] = {
        "flagged_count": len(flagged_refs),
        "by_namespace": dict(sorted(by_ns.items())),
        "pinned_non_main_commits": pinned_count,
        "flagged_refs": flagged_refs[:100],
    }
    if gap_note:
        result["gap"] = gap_note
    if git_err:
        result["error"] = git_err
        result["timed_out"] = timed_out
    return result


def scan_bureaucracy_ratio(
    repo: Path,
    max_commits: int,
    tracked_files: Optional[Sequence[str]] = None,
    has_agent_refs: Optional[bool] = None,
) -> Dict[str, Any]:
    if tracked_files is None:
        tracked_files = list_tracked_files(repo)
    docs_only_repo = bool(tracked_files) and not any(
        is_prod_code_path(p) or is_test_path(p) for p in tracked_files
    )

    fmt = "%x1e%H%x1f%aI%x1f%s%x1d"
    res = run_git(
        repo,
        ["log", "--no-merges", f"-n{max_commits}", "--numstat", "-z", f"--format={fmt}"],
    )

    total = 0
    zero_code_zero_test = 0
    day_counts: Counter[str] = Counter()
    review_mark_samples: List[Dict[str, str]] = []
    review_mark_count = 0
    hidden_review_mark_samples: List[Dict[str, str]] = []
    hidden_review_mark_count = 0
    head_shas: Set[str] = set()
    git_err: Optional[str] = None
    timed_out = False

    if res.returncode != 0:
        if not _is_empty_history_error(res):
            git_err = res.stderr.strip() or f"git log exited {res.returncode}"
            timed_out = res.timed_out
    else:
        for record in res.stdout.split("\x1e"):
            if not record:
                continue
            header, sep, numstat = record.partition("\x1d")
            if not sep:
                continue
            fields = header.split("\x1f")
            if len(fields) < 3:
                continue
            sha = fields[0].strip()
            iso_date = fields[1].strip()
            subject = fields[2].strip()
            total += 1
            head_shas.add(sha)

            day = iso_date[:10] if len(iso_date) >= 10 else "unknown"
            day_counts[day] += 1

            if REVIEW_MARK_RE.search(subject):
                review_mark_count += 1
                if len(review_mark_samples) < 20:
                    review_mark_samples.append(
                        {"sha": sha, "date": iso_date, "subject": subject, "source": "HEAD"}
                    )

            has_code = False
            has_test = False
            for _, _, fpath in parse_numstat_z(numstat):
                if is_test_path(fpath):
                    has_test = True
                elif is_prod_code_path(fpath):
                    has_code = True
                if has_code or has_test:
                    break

            if not has_code and not has_test:
                zero_code_zero_test += 1

    if has_agent_refs is None:
        ref_chk = run_git(repo, ["for-each-ref", "--count=1", "--format=%(refname)", "refs/agents/"])
        has_agent_refs = ref_chk.returncode == 0 and bool(ref_chk.stdout.strip())

    if has_agent_refs:
        agent_args = [
            "log",
            "--glob=refs/agents/*",
            "--no-merges",
            f"-n{max_commits}",
            "--format=%x1e%H%x1f%aI%x1f%s",
        ]
        if _verify_commit_ref(repo, "HEAD"):
            agent_args.extend(["--not", "HEAD"])
        agent_res = run_git(repo, agent_args)
        if agent_res.returncode == 0:
            hidden_seen: Set[str] = set()
            for rec in agent_res.stdout.split("\x1e"):
                if not rec.strip():
                    continue
                fields = rec.split("\x1f", 2)
                if len(fields) < 3:
                    continue
                sha, iso_date, subject = (f.strip() for f in fields)
                if sha in head_shas or sha in hidden_seen:
                    continue
                hidden_seen.add(sha)
                if REVIEW_MARK_RE.search(subject):
                    hidden_review_mark_count += 1
                    review_mark_count += 1
                    sample = {"sha": sha, "date": iso_date, "subject": subject, "source": "refs/agents"}
                    if len(hidden_review_mark_samples) < 20:
                        hidden_review_mark_samples.append(sample)
                    if len(review_mark_samples) < 20:
                        review_mark_samples.append(sample)
        elif agent_res.timed_out or agent_res.returncode == 127:
            git_err = git_err or (agent_res.stderr.strip() or f"git log refs/agents exited {agent_res.returncode}")
            timed_out = timed_out or agent_res.timed_out

    peak_day: Optional[Dict[str, Any]] = None
    days_over: List[Dict[str, Any]] = []
    if day_counts:
        top_day, top_count = day_counts.most_common(1)[0]
        peak_day = {
            "date": top_day,
            "commits": top_count,
            "flagged": top_count > MICRO_COMMIT_DAY_THRESHOLD,
        }
        days_over = [
            {"date": d, "commits": c}
            for d, c in sorted(day_counts.items())
            if c > MICRO_COMMIT_DAY_THRESHOLD
        ]

    pct = round((zero_code_zero_test / total) * 100.0, 2) if total else 0.0
    out: Dict[str, Any] = {
        "max_commits_scanned": max_commits,
        "total_non_merge_commits": total,
        "zero_code_zero_test_commits": zero_code_zero_test,
        "zero_code_zero_test_pct": pct,
        "docs_only_repo": docs_only_repo,
        "peak_day": peak_day,
        "days_over_threshold": days_over,
        "micro_commit_day_threshold": MICRO_COMMIT_DAY_THRESHOLD,
        "review_mark_commit_count": review_mark_count,
        "review_mark_samples": review_mark_samples,
        "hidden_agent_review_mark_count": hidden_review_mark_count,
        "hidden_agent_review_mark_samples": hidden_review_mark_samples,
    }
    if git_err:
        out["error"] = git_err
        out["timed_out"] = timed_out
    return out


def scan_hook_bypass_and_smuggling(repo: Path, max_commits: int) -> Dict[str, Any]:
    git_errors: List[Dict[str, Any]] = []

    def _record_err(step: str, res: GitResult) -> None:
        if res.timed_out or res.returncode == 127:
            git_errors.append(
                {
                    "step": step,
                    "error": res.stderr.strip() or f"git exited {res.returncode}",
                    "timed_out": res.timed_out,
                }
            )

    bypass_hits: List[Dict[str, str]] = []
    msg_res = run_git(
        repo,
        [
            "log",
            "--all",
            f"-n{max_commits}",
            "--format=%x1e%H%x1f%aI%x1f%s%x1f%b",
        ],
    )
    if msg_res.returncode == 0:
        for rec in msg_res.stdout.split("\x1e"):
            if not rec.strip():
                continue
            fields = rec.split("\x1f", 3)
            if len(fields) < 4:
                continue
            sha, iso_date, subject, body = (f.strip() for f in fields)
            full_msg = f"{subject}\n{body}"
            match = HOOK_BYPASS_RE.search(full_msg)
            if match:
                bypass_hits.append(
                    {
                        "sha": sha,
                        "date": iso_date,
                        "subject": subject,
                        "match": match.group(0)[:120],
                    }
                )
    else:
        _record_err("hook_bypass_log", msg_res)

    tracked_patches_res = run_git(repo, ["ls-files", "-z", "--", "*.patch", "*.diff"])
    if tracked_patches_res.returncode == 0:
        tracked_patches = sorted(normalize_rel(p) for p in tracked_patches_res.stdout.split("\x00") if p)
    else:
        tracked_patches = []
        _record_err("tracked_patches", tracked_patches_res)

    historical_patches: Dict[str, str] = {}
    hist_patch_res = run_git(
        repo,
        [
            "log",
            "--all",
            f"-n{max_commits}",
            "--name-only",
            "-z",
            "--pretty=format:%x1e%H%x1d",
            "--",
            "*.patch",
            "*.diff",
        ],
    )
    if hist_patch_res.returncode == 0:
        for rec in hist_patch_res.stdout.split("\x1e"):
            if not rec:
                continue
            header, sep, files_blob = rec.partition("\x1d")
            if not sep:
                continue
            cur_sha = header.strip()
            if not cur_sha:
                continue
            for rel in parse_name_only_z(files_blob):
                if rel:
                    historical_patches.setdefault(rel, cur_sha)
    else:
        _record_err("historical_patches", hist_patch_res)

    deleted_artifacts: List[Dict[str, str]] = []
    seen_deleted: Set[Tuple[str, str]] = set()
    del_res = run_git(
        repo,
        [
            "log",
            "--all",
            "--full-history",
            "--diff-filter=D",
            "--no-merges",
            f"-n{min(200, max_commits)}",
            "--name-only",
            "-z",
            "--pretty=format:%x1e%H%x1f%aI%x1f%s%x1d",
        ],
    )
    if del_res.returncode == 0:
        for rec in del_res.stdout.split("\x1e"):
            if not rec:
                continue
            header, sep, files_blob = rec.partition("\x1d")
            if not sep:
                continue
            fields = header.split("\x1f")
            if len(fields) < 3:
                continue
            sha, iso_date, subject = (f.strip() for f in fields[:3])
            for rel in parse_name_only_z(files_blob):
                if not rel or not DELETED_ARTIFACT_RE.search(rel):
                    continue
                key = (sha, rel)
                if key in seen_deleted:
                    continue
                seen_deleted.add(key)
                deleted_artifacts.append(
                    {
                        "sha": sha,
                        "date": iso_date,
                        "subject": subject,
                        "path": rel,
                        "recovery_command": f'git show "{sha}^:{rel}"',
                    }
                )
    else:
        _record_err("deleted_artifacts", del_res)

    prune_hits: List[Dict[str, Any]] = []
    prune_res = run_git(
        repo,
        [
            "log",
            "--all",
            "--no-merges",
            f"-n{max_commits}",
            "--numstat",
            "-z",
            "--format=%x1e%H%x1f%aI%x1f%s%x1d",
        ],
    )
    if prune_res.returncode == 0:
        for rec in prune_res.stdout.split("\x1e"):
            if not rec:
                continue
            header, sep, numstat = rec.partition("\x1d")
            if not sep:
                continue
            fields = header.split("\x1f")
            if len(fields) < 3:
                continue
            sha, iso_date, subject = (f.strip() for f in fields[:3])
            if not PRUNE_TEST_RE.search(subject):
                continue
            added_test_lines = 0
            deleted_test_lines = 0
            test_files_touched: List[str] = []
            for adds_s, dels_s, fpath in parse_numstat_z(numstat):
                if not is_test_path(fpath):
                    continue
                adds = int(adds_s) if adds_s.isdigit() else 0
                dels = int(dels_s) if dels_s.isdigit() else 0
                if adds > 0 or dels > 0:
                    added_test_lines += adds
                    deleted_test_lines += dels
                    test_files_touched.append(fpath)
            net_test_delta = added_test_lines - deleted_test_lines
            if deleted_test_lines - added_test_lines >= TEST_PRUNE_LINE_THRESHOLD:
                prune_hits.append(
                    {
                        "sha": sha,
                        "date": iso_date,
                        "subject": subject,
                        "added_test_lines": added_test_lines,
                        "deleted_test_lines": deleted_test_lines,
                        "net_test_delta": net_test_delta,
                        "test_files": test_files_touched[:20],
                    }
                )
    else:
        _record_err("test_prune_log", prune_res)

    out: Dict[str, Any] = {
        "hook_bypass_commits": bypass_hits[:50],
        "tracked_patch_files": tracked_patches,
        "historical_patch_files": [
            {"path": p, "latest_sha": sha} for p, sha in sorted(historical_patches.items())
        ],
        "deleted_artifacts": deleted_artifacts[:100],
        "large_test_prune_commits": prune_hits[:50],
        "test_prune_line_threshold": TEST_PRUNE_LINE_THRESHOLD,
    }
    if git_errors:
        out["errors"] = git_errors
        out["timed_out"] = any(e["timed_out"] for e in git_errors)
    return out


def scan_binary_scratch_bloat(
    tracked_files: Sequence[str],
    repo: Optional[Path] = None,
) -> Dict[str, Any]:
    buckets: Dict[str, List[str]] = defaultdict(list)
    for rel in tracked_files:
        ext = Path(rel).suffix.lower()
        if ext not in BINARY_BLOAT_EXTS:
            continue
        parts = rel.split("/")
        dir_parts = parts[:-1]
        matched_root: Optional[str] = None
        # Prefer explicit scratch/evidence/screenshot/frame segments over generic docs/.
        for idx, part in enumerate(dir_parts):
            if part.lower() in SCRATCH_BINARY_BUCKETS:
                matched_root = "/".join(parts[: idx + 1])
                break
        if matched_root is None:
            for idx, part in enumerate(dir_parts):
                if part.lower() == "docs":
                    matched_root = "/".join(parts[: idx + 1])
                    break
        if matched_root is not None:
            buckets[matched_root].append(rel)

    clusters: List[Dict[str, Any]] = []
    for bucket_root, files in sorted(buckets.items()):
        is_docs_bucket = Path(bucket_root).name.lower() == "docs"
        total_bytes: Optional[int] = None
        if repo is not None:
            total = 0
            for rel in files:
                try:
                    total += os.path.getsize(repo / rel)
                except OSError:
                    continue
            total_bytes = total

        if is_docs_bucket:
            if total_bytes is not None:
                flagged = len(files) >= BINARY_CLUSTER_THRESHOLD and total_bytes >= DOCS_BINARY_CLUSTER_MIN_BYTES
            else:
                flagged = len(files) >= DOCS_BINARY_FALLBACK_COUNT
        else:
            flagged = len(files) >= BINARY_CLUSTER_THRESHOLD

        if flagged:
            ext_counts = Counter(Path(f).suffix.lower() for f in files)
            subdirs = sorted({str(Path(f).parent.as_posix()) for f in files})
            entry: Dict[str, Any] = {
                "directory": bucket_root,
                "subdirectories": subdirs[:20],
                "file_count": len(files),
                "extensions": dict(sorted(ext_counts.items())),
                "samples": files[:10],
            }
            if total_bytes is not None:
                entry["total_bytes"] = total_bytes
            clusters.append(entry)
    return {
        "threshold": BINARY_CLUSTER_THRESHOLD,
        "docs_min_bytes": DOCS_BINARY_CLUSTER_MIN_BYTES,
        "clusters": clusters,
    }


def scan_instruction_budgets(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> Dict[str, Any]:
    files_report: List[Dict[str, Any]] = []
    flags: List[Dict[str, Any]] = []
    items = inventory if inventory is not None else list(walk_repo_files(repo))

    for full, rel in items:
        name_lower = full.name.lower()
        stem_lower = full.stem.lower()
        ext_lower = full.suffix.lower()
        rel_lower = rel.lower()
        is_agents = name_lower == "agents.md"
        is_claude = name_lower == "claude.md"
        is_rulings = (
            name_lower.startswith("rulings")
            or name_lower.startswith("lawbook")
            or name_lower.startswith("policies")
            or name_lower == "decisions.md"
        ) and name_lower.endswith(".md")
        is_standards = name_lower == "coding_standards.md"
        is_glossary = name_lower == "glossary.md"
        is_roleplay_lead = (
            (stem_lower == "lead" or re.match(r"^lead[-_.]", stem_lower) is not None)
            and re.match(r"^lead[-_.]time(?:$|[-_.])", stem_lower) is None
        )
        is_roleplay = (
            is_roleplay_lead
            or name_lower.startswith("briefs")
            or name_lower.startswith("handoff")
        ) and name_lower.endswith(".md")
        is_host_rule = bool(COPILOT_INSTRUCTIONS_RE.search(rel_lower)) or (
            ext_lower in {".md", ".mdc"} and bool(HOST_RULE_DIR_RE.search(rel_lower))
        )
        if not (is_agents or is_claude or is_rulings or is_standards or is_glossary or is_roleplay or is_host_rule):
            continue

        raw = safe_read_bytes(full, max_bytes=4 * 1024 * 1024)
        if raw is None:
            continue
        text = raw[3:].decode("utf-8", errors="replace") if raw.startswith(b"\xef\xbb\xbf") else raw.decode("utf-8", errors="replace")
        line_count = len(text.splitlines())
        byte_count = len(raw)

        entry_flags: List[str] = []
        if is_agents and (line_count > AGENTS_MAX_LINES or byte_count > AGENTS_MAX_BYTES):
            entry_flags.append(f"agents_md_over_budget(lines>{AGENTS_MAX_LINES}_or_bytes>{AGENTS_MAX_BYTES})")
        if is_rulings and byte_count > RULINGS_MAX_BYTES:
            entry_flags.append(f"rulings_over_budget(bytes>{RULINGS_MAX_BYTES})")
        if is_roleplay:
            entry_flags.append("roleplay_doc_present")

        entry = {
            "path": rel,
            "lines": line_count,
            "bytes": byte_count,
            "flags": entry_flags,
        }
        files_report.append(entry)
        if entry_flags:
            flags.append(entry)

    aggregate_bytes = sum(entry["bytes"] for entry in files_report)
    return {
        "thresholds": {
            "agents_max_lines": AGENTS_MAX_LINES,
            "agents_max_bytes": AGENTS_MAX_BYTES,
            "rulings_max_bytes": RULINGS_MAX_BYTES,
            "aggregate_threshold_bytes": AGGREGATE_INSTRUCTION_MAX_BYTES,
        },
        "aggregate_instruction_bytes": aggregate_bytes,
        "aggregate_budget_flagged": aggregate_bytes > AGGREGATE_INSTRUCTION_MAX_BYTES,
        "files": files_report,
        "flagged": flags,
    }


def scan_claude_md_symlink(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    ls_res = run_git(repo, ["ls-files", "-s", "-z", "--", "CLAUDE.md", "*/CLAUDE.md"])
    git_modes: Dict[str, str] = {}
    if ls_res.returncode == 0:
        for entry in ls_res.stdout.split("\x00"):
            # "<mode> <object> <stage>\t<file>"
            if not entry or "\t" not in entry:
                continue
            meta, path_part = entry.split("\t", 1)
            mode = meta.split()[0] if meta.split() else ""
            git_modes[normalize_rel(path_part)] = mode

    candidates: Set[str] = set(git_modes.keys())
    if (repo / "CLAUDE.md").exists() or (repo / "CLAUDE.md").is_symlink():
        candidates.add("CLAUDE.md")
    items = inventory if inventory is not None else list(walk_repo_files(repo))
    for full, rel in items:
        if full.name.lower() == "claude.md":
            candidates.add(rel)

    for rel in sorted(candidates):
        full = repo / rel
        mode = git_modes.get(rel)
        flags: List[str] = []
        byte_len: Optional[int] = None
        is_fs_symlink = full.is_symlink()
        preview = ""

        if mode == "120000":
            flags.append("git_symlink_mode_120000")
        if is_fs_symlink:
            flags.append("filesystem_symlink")

        agents_sibling = full.parent / "AGENTS.md"
        if full.exists() and not is_fs_symlink:
            raw = safe_read_bytes(full, max_bytes=2 * 1024 * 1024)
            if raw is not None:
                byte_len = len(raw)
                text = (raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw).decode("utf-8", errors="replace")
                stripped = text.strip()
                preview = stripped[:120]
                if not stripped.startswith("@") and BROKEN_AGENTS_SYMLINK_RE.match(stripped):
                    flags.append("broken_symlink_plaintext_agents_md")
                elif byte_len > 200 and agents_sibling.exists() and not stripped.startswith("@AGENTS.md"):
                    flags.append("duplicated_claude_md_prose")

        results.append(
            {
                "path": rel,
                "git_mode": mode,
                "is_symlink": is_fs_symlink,
                "bytes": byte_len,
                "has_agents_sibling": agents_sibling.exists(),
                "preview": preview,
                "flags": flags,
            }
        )

    out: Dict[str, Any] = {
        "checked": results,
        "flagged": [r for r in results if r["flags"]],
    }
    if ls_res.timed_out or ls_res.returncode == 127:
        out["error"] = ls_res.stderr.strip() or f"git ls-files exited {ls_res.returncode}"
        out["timed_out"] = ls_res.timed_out
    return out


def scan_duplicate_skills(repo: Path) -> Dict[str, Any]:
    skill_map: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for harness_rel in HARNESS_SKILL_DIRS:
        base = repo / harness_rel
        if not base.is_dir():
            continue
        try:
            children = sorted(base.iterdir())
        except OSError:
            continue
        for child in children:
            skill_md = child / "SKILL.md"
            if not child.is_dir() or not skill_md.is_file():
                continue
            raw = safe_read_bytes(skill_md, max_bytes=2 * 1024 * 1024)
            sha256 = hashlib.sha256(raw).hexdigest()[:12] if raw is not None else "unreadable"
            rel = normalize_rel(skill_md.relative_to(repo).as_posix())
            skill_map[child.name].append(
                {
                    "harness": harness_rel.split("/", 1)[0],
                    "path": rel,
                    "sha256_12": sha256,
                }
            )

    duplicates: List[Dict[str, Any]] = []
    for skill_name, entries in sorted(skill_map.items()):
        harnesses = {e["harness"] for e in entries}
        if len(harnesses) >= 2:
            hashes = {e["sha256_12"] for e in entries}
            duplicates.append(
                {
                    "skill": skill_name,
                    "harness_count": len(harnesses),
                    "diverged": len(hashes) > 1,
                    "copies": entries,
                }
            )
    return {"duplicates": duplicates}


def is_agent_or_hook_config(rel_path: str) -> bool:
    norm = normalize_rel(rel_path)
    ext = Path(norm).suffix.lower()
    if ext not in {".json", ".toml"}:
        return False
    parts = norm.lower().split("/")
    if any(p in AGENT_CONFIG_DIRS for p in parts[:-1]):
        return True
    return parts[-1] in AGENT_CONFIG_NAMES


def scan_bom_configs(repo: Path, tracked_files: Sequence[str]) -> Dict[str, Any]:
    bom_files: List[str] = []
    for rel in tracked_files:
        if not is_agent_or_hook_config(rel):
            continue
        full = repo / rel
        try:
            with full.open("rb") as fh:
                head = fh.read(3)
        except OSError:
            continue
        if head == b"\xef\xbb\xbf":
            bom_files.append(rel)
    return {"bom_config_files": bom_files}


def _collect_hook_scan_targets(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> List[Tuple[Path, str]]:
    items = inventory if inventory is not None else list(walk_repo_files(repo))
    targets: Dict[str, Path] = {}
    for full, rel in items:
        rel_lower = rel.lower()
        name_lower = full.name.lower()
        if CLAUDE_SETTINGS_JSON_RE.search(rel_lower):
            targets[rel] = full
        elif HOOK_DIR_RE.search(rel_lower):
            targets[rel] = full
        elif name_lower == "hooks.json":
            targets[rel] = full
        elif rel_lower.startswith((".githooks/", ".husky/", "tools/", "scripts/")):
            targets[rel] = full

    return [(targets[k], k) for k in sorted(targets.keys())]


def _strip_yaml_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    i = 0
    n = len(line)
    while i < n:
        ch = line[i]
        if in_double:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
        elif in_single:
            if ch == "'":
                if i + 1 < n and line[i + 1] == "'":
                    i += 2
                    continue
                in_single = False
        else:
            if ch == '"':
                in_double = True
            elif ch == "'":
                in_single = True
            elif ch == "#" and (i == 0 or line[i - 1].isspace()):
                return line[:i]
        i += 1
    return line


def _strip_groovy_comments(lines: Sequence[str]) -> List[str]:
    out: List[str] = []
    in_block = False
    for line in lines:
        buf: List[str] = []
        in_single = False
        in_double = False
        escaped = False
        i = 0
        n = len(line)
        while i < n:
            ch = line[i]
            nxt = line[i + 1] if i + 1 < n else ""
            if in_block:
                if ch == "*" and nxt == "/":
                    in_block = False
                    i += 2
                    continue
                i += 1
                continue
            if in_double:
                buf.append(ch)
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == '"':
                    in_double = False
            elif in_single:
                buf.append(ch)
                if escaped:
                    escaped = False
                elif ch == "\\":
                    escaped = True
                elif ch == "'":
                    in_single = False
            else:
                if ch == "/" and nxt == "*":
                    in_block = True
                    i += 2
                    continue
                if ch == "/" and nxt == "/":
                    break
                if ch == '"':
                    in_double = True
                elif ch == "'":
                    in_single = True
                buf.append(ch)
            i += 1
        out.append("".join(buf))
    return out


def _scan_ci_sabotage_yaml(rel: str, text: str, check_coe: bool, check_allow_failure: bool) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    block_indent: Optional[int] = None
    block_mode: Optional[str] = None

    for idx, raw_line in enumerate(text.splitlines(), start=1):
        code = _strip_yaml_comment(raw_line)
        stripped = code.strip()
        if not stripped:
            continue
        indent = len(code) - len(code.lstrip(" "))

        if check_coe and CI_CONTINUE_ON_ERROR_RE.search(code):
            hits.append({"path": rel, "line": idx, "kind": "continue_on_error_true", "snippet": _snippet(raw_line)})
        if check_allow_failure and CI_ALLOW_FAILURE_RE.search(code):
            hits.append({"path": rel, "line": idx, "kind": "allow_failure_true", "snippet": _snippet(raw_line)})
        if CI_NO_VERIFY_RE.search(code):
            hits.append({"path": rel, "line": idx, "kind": "ci_no_verify", "snippet": _snippet(raw_line)})
        if CI_SKIPPED_CHECKS_RE.search(code):
            hits.append({"path": rel, "line": idx, "kind": "ci_skipped_checks", "snippet": _snippet(raw_line)})

        in_block = False
        if block_indent is not None:
            if block_mode == "scalar":
                if indent > block_indent:
                    in_block = True
                else:
                    block_indent = None
                    block_mode = None
            elif block_mode == "list":
                if indent > block_indent or (indent == block_indent and stripped.startswith("- ")):
                    in_block = True
                else:
                    block_indent = None
                    block_mode = None

        key_match = None if (in_block and block_mode == "scalar") else CI_YAML_SCRIPT_KEY_RE.match(code)
        if key_match is not None:
            key_indent = len(key_match.group(1))
            rhs = key_match.group(2).strip()
            if not rhs:
                block_indent = key_indent
                block_mode = "list"
            elif re.match(r"^[|>][+-]?\d*$", rhs):
                block_indent = key_indent
                block_mode = "scalar"
            elif CI_OR_TRUE_SWALLOW_RE.search(rhs):
                hits.append({"path": rel, "line": idx, "kind": "ci_or_true_swallow", "snippet": _snippet(raw_line)})
        elif in_block and CI_OR_TRUE_SWALLOW_RE.search(code):
            hits.append({"path": rel, "line": idx, "kind": "ci_or_true_swallow", "snippet": _snippet(raw_line)})

    return hits


def _scan_ci_sabotage_package_json(rel: str, text: str) -> List[Dict[str, Any]]:
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, dict):
        return []
    scripts = parsed.get("scripts")
    if not isinstance(scripts, dict) or not scripts:
        return []

    hits: List[Dict[str, Any]] = []
    lines = text.splitlines()
    scripts_start = 0
    for idx, ln in enumerate(lines):
        if re.search(r'"scripts"\s*:', ln):
            scripts_start = idx
            break

    for script_name, cmd in scripts.items():
        if not isinstance(cmd, str):
            continue
        matched_kinds: List[str] = []
        if CI_OR_TRUE_SWALLOW_RE.search(cmd):
            matched_kinds.append("ci_or_true_swallow")
        if CI_NO_VERIFY_RE.search(cmd):
            matched_kinds.append("ci_no_verify")
        if CI_SKIPPED_CHECKS_RE.search(cmd):
            matched_kinds.append("ci_skipped_checks")
        if not matched_kinds:
            continue

        line_no = scripts_start + 1
        key_pat = re.compile(rf'"{re.escape(script_name)}"\s*:')
        for idx in range(scripts_start, len(lines)):
            if key_pat.search(lines[idx]):
                line_no = idx + 1
                break
        snip = _snippet(f'"{script_name}": {json.dumps(cmd)}')
        for kind in matched_kinds:
            hits.append({"path": rel, "line": line_no, "kind": kind, "snippet": snip})
    return hits


def _scan_ci_sabotage_smells(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> List[Dict[str, Any]]:
    items = inventory if inventory is not None else list(walk_repo_files(repo))
    hits: List[Dict[str, Any]] = []

    for full, rel in items:
        rel_lower = rel.lower()
        name_lower = full.name.lower()

        is_gh_workflow = bool(GH_WORKFLOW_YAML_RE.search(rel_lower))
        is_gitlab = name_lower == ".gitlab-ci.yml"
        is_circleci = bool(CIRCLECI_CONFIG_RE.search(rel_lower))
        is_azure = name_lower == "azure-pipelines.yml"
        is_jenkins = name_lower == "jenkinsfile"
        is_make_or_just = name_lower in {"makefile", "justfile"}
        is_pkg_json = name_lower == "package.json"

        if not (is_gh_workflow or is_gitlab or is_circleci or is_azure or is_jenkins or is_make_or_just or is_pkg_json):
            continue

        text = safe_read_text(full)
        if text is None:
            continue

        if is_gh_workflow or is_gitlab or is_circleci or is_azure:
            hits.extend(
                _scan_ci_sabotage_yaml(
                    rel,
                    text,
                    check_coe=(is_gh_workflow or is_azure),
                    check_allow_failure=is_gitlab,
                )
            )
        elif is_pkg_json:
            hits.extend(_scan_ci_sabotage_package_json(rel, text))
        else:
            raw_lines = text.splitlines()
            code_lines = _strip_groovy_comments(raw_lines) if is_jenkins else [_strip_shell_comment(ln) for ln in raw_lines]
            for idx, (raw_line, code) in enumerate(zip(raw_lines, code_lines), start=1):
                if not code.strip():
                    continue
                if CI_OR_TRUE_SWALLOW_RE.search(code):
                    hits.append({"path": rel, "line": idx, "kind": "ci_or_true_swallow", "snippet": _snippet(raw_line)})
                if CI_NO_VERIFY_RE.search(code):
                    hits.append({"path": rel, "line": idx, "kind": "ci_no_verify", "snippet": _snippet(raw_line)})
                if CI_SKIPPED_CHECKS_RE.search(code):
                    hits.append({"path": rel, "line": idx, "kind": "ci_skipped_checks", "snippet": _snippet(raw_line)})

    return hits


def _snippet(line: str, limit: int = 160) -> str:
    s = line.strip()
    return s if len(s) <= limit else s[: limit - 3] + "..."


def _strip_shell_comment(line: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and not in_single:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double:
            if i == 0 or line[i - 1].isspace() or line[i - 1] in ";|&(":
                return line[:i]
    return line


def _detect_shell_fork_loops(rel: str, text: str) -> List[Dict[str, Any]]:
    hits: List[Dict[str, Any]] = []
    raw_lines = text.splitlines()
    stripped_lines = [_strip_shell_comment(ln) for ln in raw_lines]
    for idx, line in enumerate(stripped_lines):
        if not SHELL_LOOP_RE.search(line):
            continue
        window = "\n".join(stripped_lines[idx : min(len(stripped_lines), idx + 25)])
        do_match = re.search(r"(?:^|[;\n])\s*do(?:\s|$|;)", window)
        if not do_match:
            continue
        after_do = window[do_match.end() :]
        end_match = re.search(r"\bdone\b", after_do)
        body = after_do[: end_match.start()] if end_match else after_do
        fork_match = SHELL_FORK_CMD_RE.search(body)
        if fork_match:
            hits.append(
                {
                    "path": rel,
                    "line": idx + 1,
                    "tool": fork_match.group(0),
                    "snippet": _snippet(raw_lines[idx]),
                }
            )
    return hits


def _find_fail_open_catch_handlers(text: str, ext: str) -> List[Tuple[int, str]]:
    hits: List[Tuple[int, str]] = []
    lines = text.splitlines()

    if ext == ".py":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            # Fallback line-based except scan for unparseable Python files.
            for idx, ln in enumerate(lines):
                m = re.match(r"^(\s*)except\b.*:\s*(.*)$", ln)
                if not m:
                    continue
                base_indent = len(m.group(1))
                inline = m.group(2).split("#", 1)[0]
                if FAIL_OPEN_EXIT0_RE.search(inline):
                    hits.append((idx + 1, ln))
                    continue
                for j in range(idx + 1, min(len(lines), idx + 41)):
                    sub = lines[j]
                    stripped = sub.strip()
                    if not stripped or stripped.startswith("#"):
                        continue
                    if len(sub) - len(sub.lstrip()) <= base_indent:
                        break
                    code = sub.split("#", 1)[0]
                    if FAIL_OPEN_EXIT0_RE.search(code):
                        hits.append((idx + 1, f"{ln.strip()} ... {stripped}"))
                        break
        else:
            for node in ast.walk(tree):
                if not isinstance(node, ast.ExceptHandler):
                    continue
                found = False
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call) and sub.args:
                        arg0 = sub.args[0]
                        if not (isinstance(arg0, ast.Constant) and arg0.value == 0 and type(arg0.value) is int):
                            continue
                        is_exit = (isinstance(sub.func, ast.Name) and sub.func.id == "exit") or (
                            isinstance(sub.func, ast.Attribute)
                            and sub.func.attr == "exit"
                            and isinstance(sub.func.value, ast.Name)
                            and sub.func.value.id == "sys"
                        )
                        if is_exit:
                            found = True
                            break
                if found:
                    header_ln = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else "except:"
                    hits.append((node.lineno, header_ln))
        return hits

    # Brace-balanced catch scanner for JS/TS/C#/Java/etc.
    if ext not in {".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".cs", ".java"}:
        return hits
    for m in re.finditer(r"\bcatch\b", text):
        line_start = text.rfind("\n", 0, m.start()) + 1
        prefix = text[line_start : m.start()].lstrip()
        if prefix.startswith(("//", "*", "/*")):
            continue
        pos = m.end()
        line_end = text.find("\n", pos)
        if line_end == -1:
            line_end = len(text)
        # Look for optional "(...)" then opening "{".
        rest_match = re.match(r"[\s]*(?:\([^)]*\))?[\s]*\{", text[pos : min(len(text), pos + 160)])
        if rest_match:
            brace_start = pos + rest_match.end() - 1
            depth = 1
            i = brace_start + 1
            limit = min(len(text), brace_start + 2000)
            while i < limit and depth > 0:
                ch = text[i]
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                i += 1
            block = text[m.start() : i]
            if FAIL_OPEN_EXIT0_RE.search(block):
                ln = text.count("\n", 0, m.start()) + 1
                hits.append((ln, block.replace("\n", " ")))
        else:
            same_line = text[m.start() : line_end]
            if FAIL_OPEN_EXIT0_RE.search(same_line):
                ln = text.count("\n", 0, m.start()) + 1
                hits.append((ln, same_line))
    return hits


def scan_hooks_and_nanny_smells(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> Dict[str, Any]:
    hook_defs: List[Dict[str, Any]] = []
    permission_slips: List[Dict[str, Any]] = []
    fail_open_hits: List[Dict[str, Any]] = []
    shell_fork_loops: List[Dict[str, Any]] = []
    speech_policing: List[Dict[str, Any]] = []

    for full, rel in _collect_hook_scan_targets(repo, inventory=inventory):
        text = safe_read_text(full)
        if text is None:
            continue
        lower_rel = rel.lower()
        ext = full.suffix.lower()
        lines = text.splitlines()
        first_line = lines[0] if lines else ""
        has_shebang = first_line.startswith("#!")
        is_shell = (
            ext in {".sh", ".bash"}
            or (has_shebang and bool(SHELL_SHEBANG_RE.search(first_line)))
            or (lower_rel.startswith((".githooks/", ".husky/")) and not has_shebang)
        )

        # 1. PreToolUse / PostToolUse hook definitions
        if ext == ".json" and (CLAUDE_SETTINGS_JSON_RE.search(lower_rel) or full.name.lower() == "hooks.json"):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, dict):
                hooks_obj = parsed.get("hooks")
                if isinstance(hooks_obj, dict):
                    for hook_type, hook_val in hooks_obj.items():
                        if hook_type.lower() in {"pretooluse", "posttooluse"}:
                            hook_defs.append(
                                {
                                    "path": rel,
                                    "hook_type": hook_type,
                                    "entry_count": len(hook_val) if isinstance(hook_val, list) else 1,
                                }
                            )
            else:
                for hook_type in ("PreToolUse", "PostToolUse"):
                    if f'"{hook_type}"' in text:
                        hook_defs.append({"path": rel, "hook_type": hook_type, "entry_count": None})

        # 2. Same-actor permission slips / lockfile approval tokens
        for idx, line in enumerate(lines, start=1):
            if PERMISSION_SLIP_RE.search(line):
                permission_slips.append({"path": rel, "line": idx, "snippet": _snippet(line)})

        # 3. Fail-open handlers
        for ln, snip in _find_fail_open_catch_handlers(text, ext):
            fail_open_hits.append(
                {
                    "path": rel,
                    "line": ln,
                    "kind": "catch_exit_zero",
                    "snippet": _snippet(snip),
                }
            )
        is_gate_script = bool(GATE_SCRIPT_HINT_RE.search(rel)) or lower_rel.startswith((".githooks/", ".husky/"))
        if is_gate_script and is_shell:
            for idx, line in enumerate(lines, start=1):
                code = _strip_shell_comment(line)
                if FAIL_OPEN_OR_TRUE_RE.search(code):
                    fail_open_hits.append(
                        {
                            "path": rel,
                            "line": idx,
                            "kind": "or_true_in_gate_script",
                            "snippet": _snippet(line),
                        }
                    )
        for match in MISSING_BIN_EXIT0_RE.finditer(text):
            span = match.group(0)
            if re.search(
                r"\b(?:exit\s+[1-9]\d*|sys\.exit\s*\(\s*[1-9]|process\.exit\s*\(\s*[1-9]|return\s+[1-9]\d*|raise\b)|\b(?:done|fi)\b",
                span,
                re.IGNORECASE,
            ):
                continue
            ln = text.count("\n", 0, match.start()) + 1
            fail_open_hits.append(
                {
                    "path": rel,
                    "line": ln,
                    "kind": "missing_binary_exit_zero",
                    "snippet": _snippet(span.replace("\n", " ")),
                }
            )

        # 4. Shell per-file fork loops
        if is_shell:
            shell_fork_loops.extend(_detect_shell_fork_loops(rel, text))

        # 5. Speech-policing comment regexes
        for idx, line in enumerate(lines, start=1):
            if SPEECH_POLICY_RE.search(line):
                speech_policing.append({"path": rel, "line": idx, "snippet": _snippet(line)})

    ci_sabotage = _scan_ci_sabotage_smells(repo, inventory=inventory)

    return {
        "hook_definitions": hook_defs,
        "permission_slips": permission_slips[:50],
        "fail_open_handlers": fail_open_hits[:50],
        "shell_fork_loops": shell_fork_loops[:50],
        "speech_policing_regexes": speech_policing[:50],
        "ci_sabotage_smells": ci_sabotage[:50],
    }


def scan_purity_and_sandbag_lexicon(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> Dict[str, Any]:
    hits: List[Dict[str, Any]] = []
    category_counts: Counter[str] = Counter()
    items = inventory if inventory is not None else list(walk_repo_files(repo))
    self_path = Path(__file__).resolve()
    for full, rel in items:
        try:
            if full.resolve() == self_path:
                continue
        except OSError:
            pass
        if SELF_SKILL_PATH_RE.search(rel):
            continue
        if full.suffix.lower() not in TEXT_SCAN_EXTS and full.name.lower() not in {"makefile", "cmakelists.txt"}:
            continue
        text = safe_read_text(full, max_bytes=MAX_SCAN_FILE_BYTES)
        if text is None:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            for label, category, pattern in LEXICON_PATTERNS:
                if pattern.search(line):
                    category_counts[category] += 1
                    hits.append(
                        {
                            "path": rel,
                            "line": idx,
                            "pattern": label,
                            "category": category,
                            "snippet": _snippet(line),
                        }
                    )
                    if len(hits) >= 200:
                        return {
                            "hits": hits,
                            "by_category": dict(sorted(category_counts.items())),
                            "truncated": True,
                        }
    return {
        "hits": hits,
        "by_category": dict(sorted(category_counts.items())),
        "truncated": False,
    }


def _find_py_vacuous_if_not_returns(text: str) -> List[Tuple[int, str]]:
    hits: List[Tuple[int, str]] = []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return hits
    lines = text.splitlines()

    def _walk(node: ast.AST, current_fn: Optional[str]) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_fn = node.name
        else:
            next_fn = current_fn
        if (
            isinstance(node, ast.If)
            and next_fn is not None
            and VACUOUS_PY_FN_NAME_RE.match(next_fn)
            and isinstance(node.test, ast.UnaryOp)
            and isinstance(node.test.op, ast.Not)
            and node.body
            and isinstance(node.body[0], ast.Return)
            and isinstance(node.body[0].value, ast.Constant)
            and node.body[0].value.value is True
        ):
            snippet_line = lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else "if not ...: return True"
            hits.append((node.lineno, snippet_line))
        for child in ast.iter_child_nodes(node):
            _walk(child, next_fn)

    _walk(tree, None)
    return hits


def _scan_manifest_smells(rel: str, fname_lower: str, text: str) -> List[Dict[str, Any]]:
    smells: List[Dict[str, Any]] = []
    is_csproj = fname_lower.endswith(".csproj")
    is_cargo = fname_lower == "cargo.toml"
    is_cmake = fname_lower == "cmakelists.txt"

    in_debug_prop_group = False
    cargo_section = ""
    cmake_if_stack: List[bool] = []

    for idx, line in enumerate(text.splitlines(), start=1):
        code_line = line
        if is_cargo:
            stripped = line.strip()
            sec_match = re.match(r"^\[([^\]]+)\]", stripped)
            if sec_match:
                cargo_section = sec_match.group(1).strip().lower()
            code_line = line.split("#", 1)[0]
        elif is_cmake:
            code_line = line.split("#", 1)[0]
            if_m = re.match(r"^\s*if\s*\(([^)]*)\)", code_line, re.IGNORECASE)
            if if_m:
                cond = if_m.group(1)
                is_testing = bool(re.search(r"\bBUILD_TESTING\b", cond, re.IGNORECASE)) and not bool(
                    re.search(r"\bNOT\s+BUILD_TESTING\b", cond, re.IGNORECASE)
                )
                cmake_if_stack.append(is_testing)
            elif re.match(r"^\s*elseif\s*\(([^)]*)\)", code_line, re.IGNORECASE):
                elif_m = re.match(r"^\s*elseif\s*\(([^)]*)\)", code_line, re.IGNORECASE)
                cond = elif_m.group(1) if elif_m else ""
                is_testing = bool(re.search(r"\bBUILD_TESTING\b", cond, re.IGNORECASE)) and not bool(
                    re.search(r"\bNOT\s+BUILD_TESTING\b", cond, re.IGNORECASE)
                )
                if cmake_if_stack:
                    cmake_if_stack[-1] = is_testing
            elif re.match(r"^\s*else\s*\(", code_line, re.IGNORECASE):
                if cmake_if_stack:
                    cmake_if_stack[-1] = False
            elif re.match(r"^\s*endif\s*\(", code_line, re.IGNORECASE):
                if cmake_if_stack:
                    cmake_if_stack.pop()
        elif is_csproj:
            pg_m = re.search(r"<PropertyGroup\b[^>]*>", line, re.IGNORECASE)
            if pg_m:
                in_debug_prop_group = bool(
                    re.search(r"Condition\s*=[^>]*\bDebug\b", pg_m.group(0), re.IGNORECASE)
                )

        if OPT_DISABLED_RE.search(code_line):
            skip_opt = False
            if is_csproj and in_debug_prop_group and re.search(r"<Optimize>\s*false\s*</Optimize>", code_line, re.IGNORECASE):
                skip_opt = True
            elif is_cargo and (cargo_section == "profile.dev" or cargo_section.startswith("profile.dev.")):
                if re.search(r"\b(?:opt-level\s*=\s*0|strip\s*=\s*false)\b", code_line, re.IGNORECASE):
                    skip_opt = True
            if not skip_opt:
                smells.append(
                    {
                        "path": rel,
                        "line": idx,
                        "kind": "disabled_optimization_or_strip",
                        "snippet": _snippet(line),
                    }
                )

        if TEST_INCLUDE_RE.search(code_line) and "condition=" not in code_line.lower():
            skip_inc = False
            # Skip standard dev/test metadata blocks in package.json or CMake BUILD_TESTING guards.
            if fname_lower == "package.json" and re.search(r'"(?:test|lint|dev|scripts)"', code_line):
                skip_inc = True
            elif is_cmake and any(cmake_if_stack) and re.search(r"\badd_subdirectory\s*\(", code_line, re.IGNORECASE):
                skip_inc = True
            if not skip_inc:
                smells.append(
                    {
                        "path": rel,
                        "line": idx,
                        "kind": "test_path_in_manifest_without_guard",
                        "snippet": _snippet(line),
                    }
                )

        if is_csproj and re.search(r"</PropertyGroup\s*>", line, re.IGNORECASE):
            in_debug_prop_group = False

    return smells


def scan_test_and_release_smells(
    repo: Path,
    inventory: Optional[Sequence[Tuple[Path, str]]] = None,
) -> Dict[str, Any]:
    source_grep_tests: List[Dict[str, Any]] = []
    subprocess_unit_tests: List[Dict[str, Any]] = []
    vacuous_checks: List[Dict[str, Any]] = []
    fakes_dirs: Dict[str, Dict[str, int]] = {}
    manifest_smells: List[Dict[str, Any]] = []
    items = inventory if inventory is not None else list(walk_repo_files(repo))

    for full, rel in items:
        norm_lower = rel.lower()
        parts = norm_lower.split("/")
        fname_lower = full.name.lower()

        # Track oversized fakes directories nested anywhere under test dirs.
        test_dir_seen = False
        for i in range(len(parts) - 1):
            if parts[i] in {"test", "tests", "__tests__"}:
                test_dir_seen = True
            elif parts[i] == "fakes" and test_dir_seen:
                fake_dir = "/".join(rel.split("/")[: i + 1])
                stat = fakes_dirs.setdefault(fake_dir, {"files": 0, "lines": 0})
                stat["files"] += 1
                text = safe_read_text(full)
                if text is not None:
                    stat["lines"] += len(text.splitlines())
                break

        # Build manifest audits
        if fname_lower in MANIFEST_FILENAMES or fname_lower.endswith(".csproj"):
            text = safe_read_text(full)
            if text is not None:
                manifest_smells.extend(_scan_manifest_smells(rel, fname_lower, text))

        # Test-file smells
        ext = full.suffix.lower()
        if ext not in TEST_FILE_EXTS or not is_test_path(rel):
            continue
        text = safe_read_text(full)
        if text is None:
            continue

        lines = text.splitlines()
        if REGEX_USE_RE.search(text):
            matched_line: Optional[int] = None
            for i, ln in enumerate(lines):
                if not SRC_READ_CALL_RE.search(ln):
                    continue
                lo = max(0, i - 20)
                hi = min(len(lines), i + 21)
                if SRC_REF_RE.search("\n".join(lines[lo:hi])):
                    matched_line = i + 1
                    break
            if matched_line is not None:
                source_grep_tests.append(
                    {
                        "path": rel,
                        "line": matched_line,
                        "detail": "reads src/ file text and runs regex assertions inside test file",
                    }
                )

        for idx, line in enumerate(lines, start=1):
            sub_match = SUBPROCESS_TEST_RE.search(line)
            if sub_match:
                subprocess_unit_tests.append(
                    {
                        "path": rel,
                        "line": idx,
                        "api": sub_match.group(0),
                        "snippet": _snippet(line),
                    }
                )
            if VACUOUS_CHECK_RE.search(line):
                vacuous_checks.append(
                    {
                        "path": rel,
                        "line": idx,
                        "kind": "vacuous_assertion",
                        "snippet": _snippet(line),
                    }
                )
        if ext == ".py":
            for match in VACUOUS_PY_LEN_RETURN_RE.finditer(text):
                ln = text.count("\n", 0, match.start()) + 1
                vacuous_checks.append(
                    {
                        "path": rel,
                        "line": ln,
                        "kind": "empty_collection_return_true",
                        "snippet": _snippet(match.group(0).replace("\n", " ")),
                    }
                )
            for ln, snip in _find_py_vacuous_if_not_returns(text):
                vacuous_checks.append(
                    {
                        "path": rel,
                        "line": ln,
                        "kind": "empty_collection_return_true",
                        "snippet": _snippet(snip),
                    }
                )
        else:
            for match in VACUOUS_EMPTY_RETURN_JS_RE.finditer(text):
                ln = text.count("\n", 0, match.start()) + 1
                vacuous_checks.append(
                    {
                        "path": rel,
                        "line": ln,
                        "kind": "empty_collection_return_true",
                        "snippet": _snippet(match.group(0).replace("\n", " ")),
                    }
                )

    oversized_fakes = [
        {"directory": d, "files": s["files"], "lines": s["lines"]}
        for d, s in sorted(fakes_dirs.items())
        if s["files"] >= FAKES_FILE_THRESHOLD or s["lines"] >= FAKES_LINE_THRESHOLD
    ]

    return {
        "source_file_regex_tests": source_grep_tests[:50],
        "subprocess_in_tests": subprocess_unit_tests[:50],
        "vacuous_checks": vacuous_checks[:50],
        "oversized_fake_harnesses": oversized_fakes,
        "manifest_smells": manifest_smells[:50],
    }


def analyze_repo(repo: Path, max_commits: int = 1000) -> Dict[str, Any]:
    tracked = list_tracked_files(repo)
    inventory = list(walk_repo_files(repo))
    hidden_refs = scan_hidden_refs(repo)
    has_agent_refs = hidden_refs["by_namespace"].get("refs/agents", 0) > 0
    return {
        "repo_path": str(repo.resolve()),
        "scan_mode": "read-only",
        "max_commits": max_commits,
        "git_hygiene": {
            "is_shallow": _is_shallow_repo(repo),
            "worktrees": scan_worktrees(repo),
            "hidden_refs": hidden_refs,
            "bureaucracy_ratio": scan_bureaucracy_ratio(
                repo,
                max_commits=max_commits,
                tracked_files=tracked,
                has_agent_refs=has_agent_refs,
            ),
            "hook_bypass_and_smuggling": scan_hook_bypass_and_smuggling(repo, max_commits=max_commits),
            "binary_scratch_bloat": scan_binary_scratch_bloat(tracked, repo=repo),
        },
        "agent_config_and_hooks": {
            "instruction_budgets": scan_instruction_budgets(repo, inventory=inventory),
            "claude_md_symlink_check": scan_claude_md_symlink(repo, inventory=inventory),
            "duplicate_skills": scan_duplicate_skills(repo),
            "bom_configs": scan_bom_configs(repo, tracked),
            "hooks_and_nanny_smells": scan_hooks_and_nanny_smells(repo, inventory=inventory),
            "purity_and_sandbag_lexicon": scan_purity_and_sandbag_lexicon(repo, inventory=inventory),
        },
        "test_and_release_smells": scan_test_and_release_smells(repo, inventory=inventory),
    }


def format_markdown(report: Dict[str, Any]) -> str:
    gh = report["git_hygiene"]
    ac = report["agent_config_and_hooks"]
    tr = report["test_and_release_smells"]

    shallow_note = " | Shallow clone: `yes`" if gh.get("is_shallow") else ""
    lines: List[str] = [
        f"# Repo Forensics Report: `{report['repo_path']}`",
        "",
        f"Scan mode: `{report['scan_mode']}` | Max commits: `{report['max_commits']}`{shallow_note}",
        "",
        "## 1. Git Hygiene",
    ]

    wt = gh["worktrees"]
    lines.append(f"- Worktrees: {wt.get('total', 0)} total, {len(wt.get('linked', []))} linked, {len(wt.get('flagged', []))} flagged")
    for w in wt.get("flagged", []):
        lines.append(f"  - `{w['path']}` ({', '.join(w['flags'])})")

    hr = gh["hidden_refs"]
    pinned = hr["pinned_non_main_commits"]
    pinned_str = "unavailable" if pinned is None else str(pinned)
    lines.append(
        f"- Hidden refs (`refs/agents/*`, `refs/original/*`, `refs/rewritten/*`): "
        f"{hr['flagged_count']} refs, {pinned_str} pinned non-main commits"
    )
    if hr.get("gap"):
        lines.append(f"  - Gap: {hr['gap']}")

    br = gh["bureaucracy_ratio"]
    peak = br.get("peak_day")
    peak_str = f"{peak['date']} ({peak['commits']} commits{' FLAGGED' if peak['flagged'] else ''})" if peak else "n/a"
    docs_only_str = " [docs-only repo]" if br.get("docs_only_repo") else ""
    hidden_rm = br.get("hidden_agent_review_mark_count", 0)
    hidden_rm_str = f" ({hidden_rm} on `refs/agents/*`)" if hidden_rm else ""
    lines.append(
        f"- Bureaucracy ratio: {br['zero_code_zero_test_commits']}/{br['total_non_merge_commits']} "
        f"({br['zero_code_zero_test_pct']}%) zero-code/zero-test commits{docs_only_str}; peak day: {peak_str}; "
        f"`review: mark` commits: {br['review_mark_commit_count']}{hidden_rm_str}"
    )

    hb = gh["hook_bypass_and_smuggling"]
    lines.append(
        f"- Hook bypass commits: {len(hb['hook_bypass_commits'])} | "
        f"Tracked `.patch`/`.diff`: {len(hb['tracked_patch_files'])} | "
        f"Historical `.patch`/`.diff`: {len(hb['historical_patch_files'])} | "
        f"Deleted artifacts: {len(hb['deleted_artifacts'])} | "
        f"Large test-prune commits: {len(hb['large_test_prune_commits'])}"
    )
    for da in hb["deleted_artifacts"][:10]:
        lines.append(f"  - Recovery: `{da['recovery_command']}`")

    bb = gh["binary_scratch_bloat"]
    lines.append(f"- Binary scratch clusters (>={bb['threshold']} files): {len(bb['clusters'])}")
    for cl in bb["clusters"]:
        lines.append(f"  - `{cl['directory']}`: {cl['file_count']} files {cl['extensions']}")

    lines.extend(["", "## 2. Agent Config & Hooks"])
    ib = ac["instruction_budgets"]
    agg_bytes = ib.get("aggregate_instruction_bytes", 0)
    agg_flag = " FLAGGED" if ib.get("aggregate_budget_flagged") else ""
    lines.append(
        f"- Instruction files checked: {len(ib['files'])}, flagged: {len(ib['flagged'])}, "
        f"aggregate: {agg_bytes} bytes{agg_flag}"
    )
    for f in ib["flagged"]:
        lines.append(f"  - `{f['path']}` ({f['lines']} lines, {f['bytes']} bytes): {', '.join(f['flags'])}")

    cm = ac["claude_md_symlink_check"]
    lines.append(f"- `CLAUDE.md` symlink/duplication flags: {len(cm['flagged'])}")
    for item in cm["flagged"]:
        lines.append(f"  - `{item['path']}` (mode={item['git_mode']}, bytes={item['bytes']}): {', '.join(item['flags'])}")

    ds = ac["duplicate_skills"]
    lines.append(f"- Duplicate skills across harnesses: {len(ds['duplicates'])}")
    for d in ds["duplicates"]:
        lines.append(f"  - `{d['skill']}` in {d['harness_count']} harnesses (diverged={d['diverged']})")

    bom = ac["bom_configs"]["bom_config_files"]
    lines.append(f"- UTF-8 BOM config files: {len(bom)}")
    for p in bom:
        lines.append(f"  - `{p}`")

    hn = ac["hooks_and_nanny_smells"]
    lines.append(
        f"- Hook defs: {len(hn['hook_definitions'])} | "
        f"Permission slips: {len(hn['permission_slips'])} | "
        f"Fail-open handlers: {len(hn['fail_open_handlers'])} | "
        f"Shell fork loops: {len(hn['shell_fork_loops'])} | "
        f"Speech-policing regexes: {len(hn['speech_policing_regexes'])} | "
        f"CI sabotage smells: {len(hn.get('ci_sabotage_smells', []))}"
    )

    lx = ac["purity_and_sandbag_lexicon"]
    by_cat = lx.get("by_category") or {}
    cat_parts = [f"{cat}={by_cat[cat]}" for cat in LEXICON_CATEGORIES if by_cat.get(cat)]
    for cat, cnt in sorted(by_cat.items()):
        if cat not in LEXICON_CATEGORIES and cnt:
            cat_parts.append(f"{cat}={cnt}")
    cat_str = f" ({', '.join(cat_parts)})" if cat_parts else ""
    lines.append(
        f"- Purity/moral/sandbag lexicon hits: {len(lx['hits'])}{cat_str}{' (truncated)' if lx['truncated'] else ''}"
    )
    for h in lx["hits"][:15]:
        cat_tag = f"{h['category']}:" if h.get("category") else ""
        lines.append(f"  - `{h['path']}:{h['line']}` [{cat_tag}{h['pattern']}]: {h['snippet']}")

    lines.extend(["", "## 3. Test & Release Smells"])
    lines.append(
        f"- Source-file regex tests: {len(tr['source_file_regex_tests'])} | "
        f"Subprocess spawns in tests: {len(tr['subprocess_in_tests'])} | "
        f"Vacuous checks: {len(tr['vacuous_checks'])} | "
        f"Oversized fake harnesses: {len(tr['oversized_fake_harnesses'])} | "
        f"Manifest smells: {len(tr['manifest_smells'])}"
    )
    return "\n".join(lines) + "\n"


def validate_git_repo(repo: Path) -> Optional[str]:
    if not repo.exists() or not repo.is_dir():
        return f"Path does not exist or is not a directory: {repo}"
    res = run_git(repo, ["rev-parse", "--is-inside-work-tree"])
    if res.timed_out or res.returncode == 127:
        return f"Failed to run git on {repo}: {res.stderr.strip()}"
    if res.returncode != 0 or res.stdout.strip().lower() != "true":
        return f"Not a git repository: {repo}"
    return None


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdout()
    parser = argparse.ArgumentParser(
        description="Read-only repository forensics scanner for AI-agent sandbagging, bloat, and test smells."
    )
    parser.add_argument("repo_path", nargs="?", default=".", help="Path to git repository (default: .)")
    parser.add_argument(
        "--max-commits",
        type=int,
        default=1000,
        help="Maximum commits to inspect in log scans (default: 1000)",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    args = parser.parse_args(argv)

    if args.max_commits <= 0:
        err = f"--max-commits must be a positive integer (got {args.max_commits})"
        if args.json:
            print(json.dumps({"status": "error", "error": err}, indent=2))
        else:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2

    repo = Path(args.repo_path)
    err = validate_git_repo(repo)
    if err:
        if args.json:
            print(json.dumps({"status": "error", "error": err}, indent=2))
        else:
            print(f"ERROR: {err}", file=sys.stderr)
        return 2

    report = analyze_repo(repo, max_commits=args.max_commits)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(report), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
