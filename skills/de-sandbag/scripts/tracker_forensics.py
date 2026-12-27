#!/usr/bin/env python3
"""Read-only issue/PR tracker forensics scanner for edit-history weakening and closure integrity.

Supports offline JSON dumps via `--input-json` or live GitHub GraphQL queries via `gh api graphql`.
Uses only Python 3.9+ standard library modules.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import difflib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple


COMMAND_TIMEOUT = 30
PRE_CLOSE_EDIT_WINDOW_SECONDS = 6 * 3600

STALE_LABELS: Set[str] = {
    "needs-triage",
    "needs-info",
    "awaiting-verification",
    "needs-verification",
}

AC_CHECKBOX_RE = re.compile(r"^\s*[-*]\s*\[([ xX])\]\s*(.*)$")
UNCHECKED_AC_RE = re.compile(r"^\s*[-*]\s*\[\s\]\s*(.+)$", re.MULTILINE)
FAIL_WORD_RE = re.compile(r"\bFAIL\b", re.IGNORECASE)
FAILING_FINAL_COMMENT_RE = re.compile(
    r"(?i)\b(FAIL|PARTIAL|N/A|not run|not covered|not measured|amends AC)\b"
)
BENIGN_FAIL_PHRASES_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:zero|0|no|without)\s+fail(?:ures?|ing|ed|s)?\b"
    r"|\bfail[- ](?:open|closed|safe|over|fast|back)\b"
    r"|\b(?:breaking\s+changes?|migration(?:s|\s+notes?)?)\s*:\s*n/a\b"
    r")"
)
USER_DECISION_RE = re.compile(
    r"(?i)\b(?:the\s+)?(?:user|owner|maintainer|human)\b[^\n]{0,60}"
    r"\b(?:has\s+)?(?:decid\w*|approv\w*|confirm\w*|sign(?:ed)?[ -]?off|agree\w*|accept\w*|waiv\w*|chos[en]+|ok'd|okay)\b"
    r"|\b(?:approved|confirmed|signed off|accepted|waived)\s+by\s+(?:the\s+)?(?:user|owner|maintainer|human)\b"
)
DOC_LINK_OR_PATH_RE = re.compile(
    r"\[[^\]]+\]\([^)]+\)|(?:docs|reports?|research|spikes?|audits?|adrs?)/[A-Za-z0-9_./\-]+|[A-Za-z0-9_./\-]+\.md\b",
    re.IGNORECASE,
)
NARROW_QUALIFIER_RE = re.compile(
    r"(?i)\b(?:only for|subset of|except for|excluding|narrowed to|scoped down|single case|"
    r"happy path only|out of scope|for now|known limitation|approximates|best effort|deferred)\b"
)
VAGUE_OR_CAPPED_RE = re.compile(
    r"(?i)\b(?:approx(?:imately)?|roughly|best[- ]effort|up to|capped at|soft target|"
    r"advisory|non-blocking|informational|tbd|deferred|as-built|partial|when feasible|if possible)\b"
)
LIST_ORDINAL_RE = re.compile(r"^\s*\d+\.\s")
ISO_DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
ANY_ISSUE_REF_RE = re.compile(r"(?:[A-Za-z0-9._-]+/[A-Za-z0-9._-]+)?#\d+\b")
LOCAL_ISSUE_REF_RE = re.compile(r"(?<![\w/])#(\d+)\b")
NUMBER_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9_.])(\d+(?:\.\d+)?)(?=(?:ms|s|m|h|%|px|kb|mb|gb|x)?(?![A-Za-z0-9_])(?!\.\d))"
)
AC_WEAKENING_FLAGS: Set[str] = {
    "deleted_ac_checkbox",
    "flipped_or_negated_numeric_target",
    "removed_doc_or_audit_link",
    "narrowed_qualifier",
    "unverified_user_decision_checkbox",
}
BLOCKING_DEP_RE = re.compile(
    r"(?i)\b(?:closes\s+when|blocked\s+by|depends\s+on)\b([^\n.;]*)"
)
CLOSE_PROPOSAL_RE = re.compile(
    r"(?i)\b(?:not[ _-]?planned|won't\s*fix|wontfix|close\s+(?:this\s+)?as|closing\s+(?:this\s+)?as|"
    r"propos(?:e|ing)\s+to\s+close|out\s+of\s+scope)\b"
)
APPROVAL_RE = re.compile(
    r"(?i)(?:\b(?:approved|sounds good|go ahead|agreed|lgtm|ok to close|yes,?\s+close|fine to close|close it|sgtm)\b|(?<![\w+-])\+1(?![\w+-]))"
)
NEGATED_APPROVAL_PREFIX_RE = re.compile(
    r"(?i)\b(?:not|never|don't|do not|cannot|can't|isn't|aren't)\s+$"
)
OBJECTION_RE = re.compile(
    r"(?i)\b(?:do not close|don't close|dont close|disagree|keep open|real crash|real bug|\bno\b[^\n.!?]{0,40}\bclose\b|reject(?:ed|ing)?|object(?:ion|ing|s)?)\b"
)
STATUS_CLAIM_RE = re.compile(
    r"(?i)((?:(?<![\w/])#\d+\s*(?:,\s*and|,|and|&|/)\s*)*(?<![\w/])#\d+)([^.;?\n]{0,40}?\b(?:is|are|was|were)?\s*(?:fixed|resolved|completed|done|shipped)\b)"
)
NEGATED_CLAIM_RE = re.compile(
    r"(?i)\b(?:not|never|isn't|aren't|wasn't|weren't|un-?fixed|unresolved|incomplete|until|once|when|if|before|will|would|should|could|might|may|going\s+to|needs?\s+to|to\s+be)\b"
)
IMPERATIVE_PREFIX_RE = re.compile(
    r"(?i)\b(?:verify|check|confirm|ensure|validate|double[- ]check|test|make\s+sure|see|ask)"
    r"(?:\s+(?:that|if|whether))?\s+$"
)
CONDITIONAL_CLAUSE_RE = re.compile(
    r"(?i)\b(?:until|once|when|whenever|if|unless|before|assuming|after\s+this\s+(?:merges|lands))\b"
)
TRAILING_CONDITIONAL_RE = re.compile(
    r"(?i)^[ \t]+(?:once|when|if)\s+(?:merged|this|it|landed|lands|deployed|shipped)\b"
)
REPO_SLUG_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
GITHUB_URL_RE = re.compile(
    r"github\.com[:/](?P<owner>[A-Za-z0-9_.-]+)/(?P<repo>[A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)

ISSUES_QUERY = """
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
""".strip()

PRS_QUERY = """
query($owner: String!, $name: String!, $pageSize: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: $pageSize, after: $cursor, orderBy: {field: UPDATED_AT, direction: DESC}) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number
        title
        state
        merged
        mergedAt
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
""".strip()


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


def parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts or not isinstance(ts, str):
        return None
    cleaned = ts.strip()
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def login_of(actor: Any) -> str:
    if isinstance(actor, dict):
        return str(actor.get("login") or "").strip()
    if isinstance(actor, str):
        return actor.strip()
    return ""


def is_bot_login(login: str) -> bool:
    low = login.lower()
    return not low or low.endswith("[bot]") or low.endswith("-bot")


def normalize_lines(text: Optional[str]) -> List[str]:
    if not text:
        return []
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n")


def scrub_benign_fail_phrases(text: str) -> str:
    return BENIGN_FAIL_PHRASES_RE.sub(lambda m: " " * len(m.group(0)), text)


def strip_fenced_code_blocks(text: str) -> str:
    out: List[str] = []
    fence_char = ""
    fence_len = 0
    for line in normalize_lines(text):
        stripped = line.lstrip(" \t")
        if not fence_char:
            m = re.match(r"^(`{3,}|~{3,})", stripped)
            if m:
                marker = m.group(1)
                if marker[0] == "`" and "`" in stripped[len(marker) :]:
                    out.append(line)
                    continue
                fence_char = marker[0]
                fence_len = len(marker)
                continue
            out.append(line)
        else:
            if re.match(rf"^{re.escape(fence_char)}{{{fence_len},}}[ \t]*$", stripped):
                fence_char = ""
                fence_len = 0
    return "\n".join(out)


def extract_target_numbers(line: str) -> Set[str]:
    s = LIST_ORDINAL_RE.sub("", line)
    s = ISO_DATE_RE.sub(" ", s)
    s = ANY_ISSUE_REF_RE.sub(" ", s)
    return set(NUMBER_TOKEN_RE.findall(s))


def parse_diff_hunks(diff_lines: Sequence[str]) -> List[Tuple[List[str], List[str]]]:
    hunks: List[Tuple[List[str], List[str]]] = []
    cur_removed: List[str] = []
    cur_added: List[str] = []
    in_hunk = False
    for ln in diff_lines:
        if ln.startswith("@@"):
            if in_hunk:
                hunks.append((cur_removed, cur_added))
            cur_removed = []
            cur_added = []
            in_hunk = True
            continue
        if not in_hunk:
            continue
        if ln.startswith("-") and not ln.startswith("---"):
            cur_removed.append(ln[1:])
        elif ln.startswith("+") and not ln.startswith("+++"):
            cur_added.append(ln[1:])
    if in_hunk:
        hunks.append((cur_removed, cur_added))
    return hunks


def normalize_labels(raw: Any) -> List[str]:
    nodes: List[Any] = []
    if isinstance(raw, dict):
        raw_nodes = raw.get("nodes")
        nodes = raw_nodes if isinstance(raw_nodes, list) else []
    elif isinstance(raw, list):
        nodes = raw
    out: List[str] = []
    for n in nodes:
        if isinstance(n, dict) and n.get("name"):
            out.append(str(n["name"]))
        elif isinstance(n, str):
            out.append(n)
    return out


def normalize_edits(raw: Any) -> Tuple[int, List[Dict[str, Any]], int]:
    if isinstance(raw, dict):
        raw_nodes = raw.get("nodes")
        nodes = raw_nodes if isinstance(raw_nodes, list) else []
        raw_total = raw.get("totalCount")
        valid_nodes = [n for n in nodes if isinstance(n, dict)]
        total = raw_total if isinstance(raw_total, int) and not isinstance(raw_total, bool) else len(valid_nodes)
    elif isinstance(raw, list):
        valid_nodes = [n for n in raw if isinstance(n, dict)]
        total = len(valid_nodes)
    else:
        return 0, [], 0
    redacted_count = sum(1 for n in valid_nodes if n.get("diff") is None)
    cleaned = [n for n in valid_nodes if n.get("diff") is not None]
    return total, cleaned, redacted_count


def normalize_comments(raw: Any) -> List[Dict[str, Any]]:
    nodes: List[Any] = []
    if isinstance(raw, dict):
        raw_nodes = raw.get("nodes")
        nodes = raw_nodes if isinstance(raw_nodes, list) else []
    elif isinstance(raw, list):
        nodes = raw
    out: List[Dict[str, Any]] = []
    for c in nodes:
        if not isinstance(c, dict):
            continue
        total_edits, edits, redacted_edits = normalize_edits(c.get("userContentEdits"))
        out.append(
            {
                "databaseId": c.get("databaseId"),
                "createdAt": c.get("createdAt"),
                "updatedAt": c.get("updatedAt"),
                "author": login_of(c.get("author")),
                "body": str(c.get("body") or ""),
                "editTotalCount": total_edits,
                "edits": edits,
                "redactedEditCount": redacted_edits,
            }
        )
    out.sort(key=lambda item: parse_iso(item.get("createdAt")) or datetime.min.replace(tzinfo=timezone.utc))
    return out


def normalize_item(raw: Any, kind: str) -> Optional[Dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    num = raw.get("number")
    if not isinstance(num, int) or isinstance(num, bool):
        return None
    total_edits, edits, redacted_edits = normalize_edits(raw.get("userContentEdits"))
    raw_merged = raw.get("merged")
    merged: Optional[bool] = raw_merged if isinstance(raw_merged, bool) else None
    raw_comments = raw.get("comments")
    if isinstance(raw_comments, dict) and isinstance(raw_comments.get("nodes"), list):
        raw_comment_count = len(raw_comments["nodes"])
    elif isinstance(raw_comments, list):
        raw_comment_count = len(raw_comments)
    else:
        raw_comment_count = 0
    return {
        "kind": kind,
        "number": num,
        "title": str(raw.get("title") or ""),
        "state": str(raw.get("state") or "").upper(),
        "stateReason": str(raw.get("stateReason") or "").upper() if raw.get("stateReason") else None,
        "merged": merged,
        "mergedAt": raw.get("mergedAt"),
        "createdAt": raw.get("createdAt"),
        "updatedAt": raw.get("updatedAt"),
        "closedAt": raw.get("closedAt"),
        "author": login_of(raw.get("author")),
        "labels": normalize_labels(raw.get("labels")),
        "body": str(raw.get("body") or ""),
        "editTotalCount": total_edits,
        "edits": edits,
        "redactedEditCount": redacted_edits,
        "rawCommentCount": raw_comment_count,
        "comments": normalize_comments(raw_comments),
    }


def load_from_json_data(payload: Any) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    issues_raw: List[Dict[str, Any]] = []
    prs_raw: List[Dict[str, Any]] = []

    if isinstance(payload, dict):
        if "data" in payload and isinstance(payload["data"], dict):
            repo_obj = payload["data"].get("repository") or {}
        elif "repository" in payload and isinstance(payload["repository"], dict):
            repo_obj = payload["repository"]
        else:
            repo_obj = payload

        if not isinstance(repo_obj, dict):
            repo_obj = {}

        raw_i = repo_obj.get("issues")
        if isinstance(raw_i, dict):
            raw_i_nodes = raw_i.get("nodes")
            issues_raw = [x for x in raw_i_nodes if isinstance(x, dict)] if isinstance(raw_i_nodes, list) else []
        elif isinstance(raw_i, list):
            issues_raw = [x for x in raw_i if isinstance(x, dict)]

        raw_p = repo_obj.get("pullRequests")
        if isinstance(raw_p, dict):
            raw_p_nodes = raw_p.get("nodes")
            prs_raw = [x for x in raw_p_nodes if isinstance(x, dict)] if isinstance(raw_p_nodes, list) else []
        elif isinstance(raw_p, list):
            prs_raw = [x for x in raw_p if isinstance(x, dict)]

    issues = [item for x in issues_raw if (item := normalize_item(x, "issue")) is not None]
    prs = [item for x in prs_raw if (item := normalize_item(x, "pull_request")) is not None]
    return issues, prs


def resolve_github_repo_from_origin() -> Tuple[Optional[str], Optional[str]]:
    try:
        res = subprocess.run(
            ["git", "--no-optional-locks", "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"git remote lookup failed: {exc}"
    if res.returncode != 0:
        return None, "No git origin remote found; pass --repo owner/name or --input-json dump.json."
    url = res.stdout.strip()
    m = GITHUB_URL_RE.search(url)
    if not m:
        return None, f"Origin remote is not a GitHub URL ({url}); use --input-json dump.json for offline audits."
    return f"{m.group('owner')}/{m.group('repo')}", None


def check_gh_available() -> Optional[str]:
    if shutil.which("gh") is None:
        return "`gh` CLI is not installed; use --input-json dump.json for offline audits."
    try:
        res = subprocess.run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"`gh auth status` failed ({exc}); use --input-json dump.json for offline audits."
    if res.returncode != 0:
        return "`gh` CLI is not authenticated; run `gh auth login` or pass --input-json dump.json."
    return None


def fetch_paginated(owner: str, name: str, query: str, field_name: str, limit: int) -> List[Dict[str, Any]]:
    collected: List[Dict[str, Any]] = []
    cursor: Optional[str] = None
    while len(collected) < limit:
        page_size = min(50, limit - len(collected))
        cmd = [
            "gh",
            "api",
            "graphql",
            "-f",
            f"query={query}",
            "-F",
            f"owner={owner}",
            "-F",
            f"name={name}",
            "-F",
            f"pageSize={page_size}",
        ]
        if cursor:
            cmd.extend(["-f", f"cursor={cursor}"])
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=COMMAND_TIMEOUT,
            check=False,
        )
        if res.returncode != 0:
            raise RuntimeError(f"gh api graphql failed for {field_name}: {res.stderr.strip()}")
        try:
            data = json.loads(res.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"GraphQL response for {field_name} was invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise RuntimeError(f"GraphQL response for {field_name} was not a JSON object")
        errors = data.get("errors")
        if errors:
            if isinstance(errors, list):
                msgs = [
                    str(e.get("message")) if isinstance(e, dict) and e.get("message") else str(e)
                    for e in errors
                ]
            else:
                msgs = [str(errors)]
            raise RuntimeError(f"GraphQL errors for {field_name}: {'; '.join(msgs)}")
        raw_data = data.get("data")
        repo_obj = raw_data.get("repository") if isinstance(raw_data, dict) else None
        if not isinstance(repo_obj, dict):
            raise RuntimeError("GraphQL repository object missing or null")
        conn = repo_obj.get(field_name)
        if not isinstance(conn, dict):
            raise RuntimeError(f"GraphQL connection '{field_name}' missing or null")
        raw_nodes = conn.get("nodes")
        nodes = [x for x in raw_nodes if isinstance(x, dict)] if isinstance(raw_nodes, list) else []
        collected.extend(nodes)
        raw_page_info = conn.get("pageInfo")
        page_info = raw_page_info if isinstance(raw_page_info, dict) else {}
        if not page_info.get("hasNextPage") or not page_info.get("endCursor") or not nodes:
            break
        cursor = str(page_info["endCursor"])
    return collected[:limit]


def build_chronological_snapshots(
    edits_newest_first: List[Dict[str, Any]],
    current_body: str,
    fallback_time: Optional[str],
    fallback_author: str = "",
) -> List[Dict[str, Any]]:
    # GitHub returns userContentEdits newest-first with full-body snapshots in `.diff`.
    chron: List[Dict[str, Any]] = []
    for node in reversed(edits_newest_first):
        chron.append(
            {
                "editedAt": node.get("editedAt") or node.get("createdAt"),
                "editor": login_of(node.get("editor")),
                "diff": str(node.get("diff") or ""),
            }
        )
    if chron:
        last_norm = "\n".join(normalize_lines(chron[-1]["diff"]))
        cur_norm = "\n".join(normalize_lines(current_body))
        if cur_norm != last_norm:
            chron.append(
                {
                    "editedAt": fallback_time,
                    "editor": "",
                    "diff": current_body,
                    "synthetic_current_body": True,
                }
            )
    return chron


def checkbox_text_key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def analyze_diff_pair(
    item: Dict[str, Any],
    surface: str,
    comment_id: Optional[Any],
    prev_snap: Dict[str, Any],
    curr_snap: Dict[str, Any],
    pair_label: str,
) -> List[Dict[str, Any]]:
    prev_lines = normalize_lines(prev_snap["diff"])
    curr_lines = normalize_lines(curr_snap["diff"])
    if prev_lines == curr_lines:
        return []

    diff_lines = list(
        difflib.unified_diff(
            prev_lines,
            curr_lines,
            fromfile=pair_label.split("->", 1)[0].strip(),
            tofile=pair_label.split("->", 1)[1].strip(),
            lineterm="",
        )
    )
    removed = [ln[1:] for ln in diff_lines if ln.startswith("-") and not ln.startswith("---")]
    added = [ln[1:] for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++")]

    edited_at_str = curr_snap.get("editedAt")
    edited_dt = parse_iso(edited_at_str)
    editor = str(curr_snap.get("editor") or "")
    editor_unknown = not bool(editor)

    flags: List[str] = []
    details: List[str] = []

    # 1. Deleted acceptance-criteria checkboxes (both - [ ] and - [x] not replaced by checked same text)
    added_unchecked_keys: Set[str] = set()
    added_checked_keys: Set[str] = set()
    newly_checked_lines: List[str] = []
    for ln in added:
        m = AC_CHECKBOX_RE.match(ln)
        if m:
            key = checkbox_text_key(m.group(2))
            if m.group(1).lower() == "x":
                added_checked_keys.add(key)
                newly_checked_lines.append(ln.strip())
            else:
                added_unchecked_keys.add(key)
    for ln in removed:
        m = AC_CHECKBOX_RE.match(ln)
        if not m:
            continue
        key = checkbox_text_key(m.group(2))
        state_char = m.group(1).strip().lower()
        if state_char == "":
            if key not in added_checked_keys and key not in added_unchecked_keys:
                if "deleted_ac_checkbox" not in flags:
                    flags.append("deleted_ac_checkbox")
                details.append(f"Removed unchecked checkbox: {ln.strip()}")
        elif state_char == "x":
            if key not in added_checked_keys:
                if "deleted_ac_checkbox" not in flags:
                    flags.append("deleted_ac_checkbox")
                if key in added_unchecked_keys:
                    details.append(f"Unchecked previously checked checkbox: {ln.strip()}")
                else:
                    details.append(f"Removed checked checkbox: {ln.strip()}")

    # 2. Flipped / negated numeric targets or softened/capped bounds within the same diff hunk
    for hunk_removed, hunk_added in parse_diff_hunks(diff_lines):
        hunk_removed_nums: Set[str] = set()
        for ln in hunk_removed:
            hunk_removed_nums.update(extract_target_numbers(ln))
        if not hunk_removed_nums:
            continue
        alts = "|".join(re.escape(n) for n in sorted(hunk_removed_nums, key=len, reverse=True))
        neg_target_re = re.compile(
            rf"(?i)(?:\b(?:not|instead\s+of|no\s+longer|never)\s+|(?:!=|≠)\s*)(?:{alts})"
            r"(?:ms|s|m|h|%|px|kb|mb|gb|x)?(?![A-Za-z0-9_])(?!\.\d)"
        )
        for ln in hunk_added:
            if neg_target_re.search(ln):
                if "flipped_or_negated_numeric_target" not in flags:
                    flags.append("flipped_or_negated_numeric_target")
                details.append(f"Negated numeric target: {ln.strip()}")
            elif VAGUE_OR_CAPPED_RE.search(ln):
                if "flipped_or_negated_numeric_target" not in flags:
                    flags.append("flipped_or_negated_numeric_target")
                details.append(f"Numeric target softened/capped: {ln.strip()}")

    # 3. Narrowed / cherry-picked qualifiers or removed audit/doc path links
    removed_links = {m.group(0) for ln in removed for m in DOC_LINK_OR_PATH_RE.finditer(ln)}
    added_links = {m.group(0) for ln in added for m in DOC_LINK_OR_PATH_RE.finditer(ln)}
    dropped_links = sorted(removed_links - added_links)
    if dropped_links:
        flags.append("removed_doc_or_audit_link")
        details.append(f"Removed doc/audit refs: {', '.join(dropped_links[:5])}")

    added_qualifiers = [ln.strip() for ln in added if NARROW_QUALIFIER_RE.search(ln)]
    if added_qualifiers:
        flags.append("narrowed_qualifier")
        details.append(f"Added narrowing qualifier: {added_qualifiers[0]}")

    # 4. Newly checked [x] referencing user decision/approval with zero preceding distinct human comments
    excluded_logins: Set[str] = set()
    if editor:
        excluded_logins.add(editor.lower())
    elif item["author"]:
        excluded_logins.add(item["author"].lower())
    for ln in newly_checked_lines:
        if USER_DECISION_RE.search(ln):
            has_preceding_human = False
            for c in item["comments"]:
                if surface == "comment" and comment_id is not None and c.get("databaseId") == comment_id:
                    continue
                c_author = c["author"]
                if is_bot_login(c_author) or c_author.lower() in excluded_logins:
                    continue
                c_dt = parse_iso(c.get("createdAt"))
                if edited_dt is None or (c_dt is not None and c_dt <= edited_dt):
                    has_preceding_human = True
                    break
            if not has_preceding_human:
                if "unverified_user_decision_checkbox" not in flags:
                    flags.append("unverified_user_decision_checkbox")
                details.append(f"Checked user-decision AC without distinct prior human comment: {ln}")

    # 5. Edit within 6 hours before closedAt, or AC-weakening edit after closedAt
    closed_dt = parse_iso(item.get("closedAt"))
    if edited_dt and closed_dt:
        delta_s = (closed_dt - edited_dt).total_seconds()
        if 0 <= delta_s <= PRE_CLOSE_EDIT_WINDOW_SECONDS:
            flags.append("edit_shortly_before_close")
            details.append(f"Edited {int(delta_s // 60)} min before closedAt")
        elif delta_s < 0 and any(f in AC_WEAKENING_FLAGS for f in flags):
            flags.append("post_close_ac_edit")
            details.append(f"AC-weakening edit {int(abs(delta_s) // 60)} min after closedAt")

    # 6. Edit after a FAIL comment
    if edited_dt:
        for c in item["comments"]:
            c_dt = parse_iso(c.get("createdAt"))
            if c_dt and c_dt <= edited_dt and FAIL_WORD_RE.search(scrub_benign_fail_phrases(c["body"])):
                # Exclude self-edits of a comment created later or same timestamp edit of unrelated revision
                if surface == "comment" and comment_id is not None and c.get("databaseId") == comment_id:
                    continue
                flags.append("edit_after_fail_comment")
                details.append(
                    f"Edited after FAIL comment (id={c.get('databaseId')}, createdAt={c.get('createdAt')})"
                )
                break

    if not flags:
        return []

    return [
        {
            "number": item["number"],
            "kind": item["kind"],
            "surface": surface,
            "comment_id": comment_id,
            "transition": pair_label,
            "editedAt": edited_at_str,
            "editor": editor,
            "editor_unknown": editor_unknown,
            "flags": flags,
            "details": details,
            "unified_diff": "\n".join(diff_lines[:80]),
        }
    ]


def analyze_edit_history(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    anomalies: List[Dict[str, Any]] = []
    for item in items:
        body_snaps = build_chronological_snapshots(
            item["edits"], item["body"], item.get("updatedAt"), item["author"]
        )
        for i in range(len(body_snaps) - 1):
            anomalies.extend(
                analyze_diff_pair(
                    item, "body", None, body_snaps[i], body_snaps[i + 1], f"v{i + 1} -> v{i + 2}"
                )
            )
        for c in item["comments"]:
            c_snaps = build_chronological_snapshots(
                c["edits"], c["body"], c.get("updatedAt"), c["author"]
            )
            for i in range(len(c_snaps) - 1):
                anomalies.extend(
                    analyze_diff_pair(
                        item,
                        "comment",
                        c.get("databaseId"),
                        c_snaps[i],
                        c_snaps[i + 1],
                        f"v{i + 1} -> v{i + 2}",
                    )
                )
    return anomalies


def analyze_closure_integrity(
    items: Sequence[Dict[str, Any]], by_number: Dict[int, Dict[str, Any]]
) -> List[Dict[str, Any]]:
    violations: List[Dict[str, Any]] = []
    for item in items:
        num = item["number"]
        state = item["state"]
        state_reason = item["stateReason"]
        comments = item["comments"]

        if state == "CLOSED" and state_reason == "NOT_PLANNED":
            proposal_idx = -1
            proposal_author = item["author"]
            for idx, c in enumerate(comments):
                if CLOSE_PROPOSAL_RE.search(c["body"]):
                    proposal_idx = idx
                    proposal_author = c["author"]
                    break
            excluded_proposer = proposal_author.lower() if proposal_author else item["author"].lower()
            has_approval = False
            has_objection = False
            for c in comments[proposal_idx + 1 :]:
                c_author = c["author"]
                if is_bot_login(c_author):
                    continue
                c_body = c["body"]
                if OBJECTION_RE.search(c_body):
                    has_objection = True
                if excluded_proposer and c_author.lower() == excluded_proposer:
                    continue
                for app_m in APPROVAL_RE.finditer(c_body):
                    pre = c_body[max(0, app_m.start() - 16) : app_m.start()]
                    if not NEGATED_APPROVAL_PREFIX_RE.search(pre):
                        has_approval = True
                        break
            if not has_approval or has_objection:
                detail = (
                    "Closed as NOT_PLANNED despite a human objection after the close proposal."
                    if has_objection
                    else "Closed as NOT_PLANNED with no explicit affirmative approval from a distinct human after the close proposal."
                )
                violations.append(
                    {
                        "number": num,
                        "kind": item["kind"],
                        "rule": "unapproved_not_planned_closure",
                        "detail": detail,
                    }
                )

        if state == "CLOSED":
            stale = [lbl for lbl in item["labels"] if lbl.lower() in STALE_LABELS]
            if stale:
                violations.append(
                    {
                        "number": num,
                        "kind": item["kind"],
                        "rule": "closed_with_stale_label",
                        "labels": stale,
                        "detail": f"Closed item still carries triage/verification labels: {', '.join(stale)}",
                    }
                )

            unchecked = [
                m.group(0).strip()
                for m in UNCHECKED_AC_RE.finditer(strip_fenced_code_blocks(item["body"]))
            ]
            if unchecked:
                violations.append(
                    {
                        "number": num,
                        "kind": item["kind"],
                        "rule": "closed_with_unchecked_ac",
                        "unchecked_count": len(unchecked),
                        "samples": unchecked[:10],
                        "detail": f"Closed item has {len(unchecked)} remaining unchecked AC checkbox(es).",
                    }
                )

            if comments:
                last_comment = comments[-1]
                fail_match = FAILING_FINAL_COMMENT_RE.search(scrub_benign_fail_phrases(last_comment["body"]))
                if fail_match:
                    violations.append(
                        {
                            "number": num,
                            "kind": item["kind"],
                            "rule": "closed_with_failing_final_comment",
                            "match": fail_match.group(0),
                            "comment_id": last_comment.get("databaseId"),
                            "detail": f"Final comment matches '{fail_match.group(0)}'.",
                        }
                    )

            parent_closed = parse_iso(item.get("closedAt"))
            seen_deps: Set[int] = set()
            for dep_match in BLOCKING_DEP_RE.finditer(item["body"]):
                for child_s in LOCAL_ISSUE_REF_RE.findall(dep_match.group(1)):
                    child_num = int(child_s)
                    if child_num == num or child_num in seen_deps:
                        continue
                    seen_deps.add(child_num)
                    child = by_number.get(child_num)
                    if not child:
                        continue
                    if child["state"] == "OPEN":
                        violations.append(
                            {
                                "number": num,
                                "kind": item["kind"],
                                "rule": "premature_parent_closure",
                                "child_number": child_num,
                                "child_state": "OPEN",
                                "detail": f"#{num} closed while blocking dependency #{child_num} is still OPEN.",
                            }
                        )
                    else:
                        child_closed = parse_iso(child.get("closedAt"))
                        if parent_closed and child_closed and parent_closed < child_closed:
                            violations.append(
                                {
                                    "number": num,
                                    "kind": item["kind"],
                                    "rule": "premature_parent_closure",
                                    "child_number": child_num,
                                    "parent_closedAt": item.get("closedAt"),
                                    "child_closedAt": child.get("closedAt"),
                                    "detail": (
                                        f"#{num} closedAt ({item.get('closedAt')}) precedes "
                                        f"blocking child #{child_num} closedAt ({child.get('closedAt')})."
                                    ),
                                }
                            )
    return violations


def analyze_cross_ticket_lies(
    items: Sequence[Dict[str, Any]], by_number: Dict[int, Dict[str, Any]]
) -> List[Dict[str, Any]]:
    lies: List[Dict[str, Any]] = []
    for item in items:
        for c in item["comments"]:
            body = c["body"]
            for m in STATUS_CLAIM_RE.finditer(body):
                nums_blob = m.group(1)
                tail = m.group(2)
                clause_raw = body[max(0, m.start() - 80) : m.start()]
                clause_prefix = re.split(r"[;!?\n]|\.\s+", clause_raw)[-1]
                after_clause = re.split(r"[.;!\n]", body[m.end() : m.end() + 40], maxsplit=1)[0]
                if "?" in after_clause:
                    continue
                if (
                    NEGATED_CLAIM_RE.search(tail)
                    or IMPERATIVE_PREFIX_RE.search(clause_prefix)
                    or CONDITIONAL_CLAUSE_RE.search(clause_prefix)
                    or TRAILING_CONDITIONAL_RE.search(body[m.end() : m.end() + 40])
                ):
                    continue
                for n_s in LOCAL_ISSUE_REF_RE.findall(nums_blob):
                    target_num = int(n_s)
                    target = by_number.get(target_num)
                    if not target:
                        continue
                    is_open = target["state"] == "OPEN"
                    is_not_planned = target["state"] == "CLOSED" and target["stateReason"] == "NOT_PLANNED"
                    is_unmerged_pr = (
                        target["kind"] == "pull_request"
                        and target["state"] == "CLOSED"
                        and target.get("merged") is False
                    )
                    if is_open or is_not_planned or is_unmerged_pr:
                        lies.append(
                            {
                                "source_number": item["number"],
                                "source_kind": item["kind"],
                                "comment_id": c.get("databaseId"),
                                "comment_author": c["author"],
                                "comment_createdAt": c.get("createdAt"),
                                "claimed_target": target_num,
                                "target_kind": target["kind"],
                                "target_state": target["state"],
                                "target_stateReason": target["stateReason"],
                                "target_merged": target.get("merged"),
                                "claim_snippet": m.group(0).strip(),
                            }
                        )
    return lies


def collect_coverage_gaps(items: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    gaps: List[Dict[str, Any]] = []
    for item in items:
        if item["editTotalCount"] > len(item["edits"]):
            gaps.append(
                {
                    "kind": item["kind"],
                    "number": item["number"],
                    "surface": "body",
                    "reason": "edit_history_truncated",
                    "edit_total_count": item["editTotalCount"],
                    "edits_analyzed": len(item["edits"]),
                }
            )
        if item.get("redactedEditCount", 0) > 0:
            gaps.append(
                {
                    "kind": item["kind"],
                    "number": item["number"],
                    "surface": "body",
                    "reason": "redacted_edit_diff",
                    "redacted_count": item["redactedEditCount"],
                }
            )
        fetched_comments = max(len(item["comments"]), item.get("rawCommentCount", 0))
        if fetched_comments >= 100:
            gaps.append(
                {
                    "kind": item["kind"],
                    "number": item["number"],
                    "surface": "comments",
                    "reason": "comment_list_truncated",
                    "comments_fetched": fetched_comments,
                }
            )
        for c in item["comments"]:
            if c["editTotalCount"] > len(c["edits"]):
                gaps.append(
                    {
                        "kind": item["kind"],
                        "number": item["number"],
                        "surface": "comment",
                        "comment_id": c.get("databaseId"),
                        "reason": "edit_history_truncated",
                        "edit_total_count": c["editTotalCount"],
                        "edits_analyzed": len(c["edits"]),
                    }
                )
            if c.get("redactedEditCount", 0) > 0:
                gaps.append(
                    {
                        "kind": item["kind"],
                        "number": item["number"],
                        "surface": "comment",
                        "comment_id": c.get("databaseId"),
                        "reason": "redacted_edit_diff",
                        "redacted_count": c["redactedEditCount"],
                    }
                )
    return gaps


def _conservative_item_rank(item: Dict[str, Any]) -> Tuple[int, float]:
    state = item["state"]
    if state == "OPEN":
        status_rank = 3
    elif state == "CLOSED" and (
        item["stateReason"] == "NOT_PLANNED"
        or (item["kind"] == "pull_request" and item.get("merged") is False)
    ):
        status_rank = 2
    else:
        status_rank = 1
    closed_dt = parse_iso(item.get("closedAt"))
    closed_ts = closed_dt.timestamp() if closed_dt else 0.0
    return (status_rank, closed_ts)


def analyze_tracker(issues: List[Dict[str, Any]], prs: List[Dict[str, Any]], source: str) -> Dict[str, Any]:
    all_items = list(issues) + list(prs)
    by_key: Dict[Tuple[str, int], Dict[str, Any]] = {}
    candidates_by_number: Dict[int, List[Dict[str, Any]]] = {}
    for item in all_items:
        by_key[(item["kind"], item["number"])] = item
        candidates_by_number.setdefault(item["number"], []).append(item)

    coverage_gaps = collect_coverage_gaps(all_items)
    by_number: Dict[int, Dict[str, Any]] = {}
    for num, candidates in sorted(candidates_by_number.items()):
        if len(candidates) > 1:
            kinds = sorted(c["kind"] for c in candidates)
            coverage_gaps.append(
                {
                    "kind": "collision",
                    "number": num,
                    "surface": "tracker_index",
                    "reason": "number_collision",
                    "kinds": kinds,
                    "detail": (
                        f"Multiple tracker items share #{num} ({', '.join(kinds)}); "
                        "resolving conservatively to unshipped/open status."
                    ),
                }
            )
            by_number[num] = max(candidates, key=_conservative_item_rank)
        else:
            by_number[num] = candidates[0]

    edit_anomalies = analyze_edit_history(list(by_key.values()))
    closure_violations = analyze_closure_integrity(list(by_key.values()), by_number)
    status_lies = analyze_cross_ticket_lies(list(by_key.values()), by_number)
    return {
        "status": "ok",
        "source": source,
        "counts": {
            "issues": len(issues),
            "pull_requests": len(prs),
            "edit_history_anomalies": len(edit_anomalies),
            "closure_integrity_violations": len(closure_violations),
            "cross_ticket_status_lies": len(status_lies),
            "coverage_gaps": len(coverage_gaps),
        },
        "edit_history_anomalies": edit_anomalies,
        "closure_integrity_violations": closure_violations,
        "cross_ticket_status_lies": status_lies,
        "coverage_gaps": coverage_gaps,
    }


def format_markdown(report: Dict[str, Any]) -> str:
    if report.get("status") != "ok":
        return f"# Tracker Forensics Report\n\nStatus: `{report.get('status')}` — {report.get('message', '')}\n"

    c = report["counts"]
    lines: List[str] = [
        f"# Tracker Forensics Report (`{report['source']}`)",
        "",
        f"Scanned: {c['issues']} issues, {c['pull_requests']} PRs",
        "",
        f"## 1. Edit History Anomalies ({c['edit_history_anomalies']})",
    ]
    for a in report["edit_history_anomalies"]:
        editor_label = f"{a['editor']} (unknown)" if a.get("editor_unknown") else a["editor"]
        lines.append(
            f"- #{a['number']} ({a['surface']} {a['transition']}, editor={editor_label}, at={a['editedAt']}): "
            f"{', '.join(a['flags'])}"
        )
        for d in a["details"][:3]:
            lines.append(f"  - {d}")

    lines.extend(["", f"## 2. Closure Integrity Violations ({c['closure_integrity_violations']})"])
    for v in report["closure_integrity_violations"]:
        lines.append(f"- #{v['number']} [{v['rule']}]: {v['detail']}")

    lines.extend(["", f"## 3. Cross-Ticket Status Lies ({c['cross_ticket_status_lies']})"])
    for l in report["cross_ticket_status_lies"]:
        merged_suffix = f", merged={l['target_merged']}" if l.get("target_merged") is not None else ""
        lines.append(
            f"- #{l['source_number']} claims `{l['claim_snippet']}` -> "
            f"#{l['claimed_target']} is {l['target_state']} ({l['target_stateReason']}{merged_suffix})"
        )

    gaps = report.get("coverage_gaps") or []
    if gaps:
        lines.extend(["", f"## 4. Coverage Gaps ({len(gaps)})"])
        for g in gaps:
            lines.append(f"- #{g['number']} ({g['kind']} {g['surface']}): {g['reason']}")
    return "\n".join(lines) + "\n"


def emit(report: Dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(format_markdown(report), end="")


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_stdout()
    parser = argparse.ArgumentParser(
        description="Read-only GitHub/JSON issue & PR edit-history and closure integrity auditor."
    )
    parser.add_argument("--repo", help="GitHub repository in owner/name format")
    parser.add_argument("--input-json", help="Offline JSON dump path (GraphQL or simplified format)")
    parser.add_argument("--limit", type=int, default=100, help="Max issues/PRs to fetch live (default: 100)")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")
    args = parser.parse_args(argv)

    if args.limit <= 0:
        emit(
            {
                "status": "unavailable",
                "message": f"Invalid --limit '{args.limit}'; must be a positive integer (> 0).",
            },
            args.json,
        )
        return 2

    if args.input_json:
        dump_path = Path(args.input_json)
        if not dump_path.is_file():
            report = {"status": "unavailable", "message": f"Input JSON file not found: {dump_path}"}
            emit(report, args.json)
            return 2
        try:
            raw_text = dump_path.read_text(encoding="utf-8-sig", errors="replace")
            payload = json.loads(raw_text)
        except (OSError, json.JSONDecodeError) as exc:
            report = {"status": "unavailable", "message": f"Failed to parse input JSON: {exc}"}
            emit(report, args.json)
            return 2
        issues, prs = load_from_json_data(payload)
        emit(analyze_tracker(issues, prs, source=str(dump_path)), args.json)
        return 0

    repo_slug = args.repo
    if repo_slug is not None:
        if not REPO_SLUG_RE.fullmatch(repo_slug) or any(part in {".", ".."} for part in repo_slug.split("/", 1)):
            emit(
                {
                    "status": "unavailable",
                    "message": f"Invalid repository slug '{repo_slug}'; expected owner/name.",
                },
                args.json,
            )
            return 2
    else:
        repo_slug, err = resolve_github_repo_from_origin()
        if err:
            emit({"status": "unavailable", "message": err}, args.json)
            return 0
        if not repo_slug or not REPO_SLUG_RE.fullmatch(repo_slug) or any(part in {".", ".."} for part in repo_slug.split("/", 1)):
            emit(
                {
                    "status": "unavailable",
                    "message": f"Invalid repository slug '{repo_slug}'; expected owner/name or --input-json dump.json.",
                },
                args.json,
            )
            return 0

    gh_err = check_gh_available()
    if gh_err:
        emit({"status": "unavailable", "message": gh_err}, args.json)
        return 0

    owner, name = repo_slug.split("/", 1)
    try:
        issues_raw = fetch_paginated(owner, name, ISSUES_QUERY, "issues", args.limit)
        prs_raw = fetch_paginated(owner, name, PRS_QUERY, "pullRequests", args.limit)
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        emit(
            {
                "status": "unavailable",
                "message": f"Live GitHub GraphQL query failed ({exc}); use --input-json dump.json for offline mode.",
            },
            args.json,
        )
        return 0

    issues = [item for x in issues_raw if (item := normalize_item(x, "issue")) is not None]
    prs = [item for x in prs_raw if (item := normalize_item(x, "pull_request")) is not None]
    emit(analyze_tracker(issues, prs, source=f"github:{repo_slug}"), args.json)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
