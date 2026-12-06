#!/usr/bin/env python3
"""Trip Sitter Multi-Transport Telemetry & Eval Ledger (Zero Third-Party Dependencies).

Python 3.9+ stdlib-only CLI that logs /trip-check runs and evals/planted_hallucinations.json
calibration results locally to .tripsitter/{runs,evals}.jsonl and optionally syncs them to
any user-linked Google Sheet across all communication surfaces:

  1. Universal Apps Script Webhook (--link-webhook / TRIP_SITTER_WEBHOOK_URL)
     Works from ANY terminal, Gemini CLI, Antigravity Cloud, GitHub Actions CI, or curl.
  2. Google Sheets REST API v4 (TRIP_SITTER_GOOGLE_TOKEN or `gcloud` ADC)
     Direct HTTPS sync with zero third-party Python packages.
  3. Antigravity `gsheets` Plugin CLI (automatic inside Antigravity agent sessions)
  4. Offline-First Local JSONL (.tripsitter/runs.jsonl & .tripsitter/evals.jsonl)
     Never loses runs or evals; replay queued rows anytime with --sync-pending.

Config resolution precedence (highest to lowest):
  1. Explicit CLI flags: --sheet / --webhook
  2. Environment variables: TRIP_SITTER_SHEET_ID / TRIP_SITTER_WEBHOOK_URL
  3. Repo config: <repo-root>/.tripsitter.json (opt-out always honored; remote targets
     require trust via --link-sheet/--link-webhook --scope repo or --trust-repo-config)
  4. Global user config: ~/.config/trip-sitter/config.json (0600 permissions)
  5. Unlinked: local JSONL logging only; skips remote Sheet sync cleanly
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REPO_ROOT = Path.cwd()
DEFAULT_REPO_CONFIG_NAME = ".tripsitter.json"
DEFAULT_LEDGER_REL = Path(".tripsitter/runs.jsonl")
DEFAULT_EVAL_LEDGER_REL = Path(".tripsitter/evals.jsonl")
DEFAULT_REPORTS_REL = Path(".tripsitter/reports")
DEFAULT_GLOBAL_CONFIG = Path.home() / ".config" / "trip-sitter" / "config.json"

VALID_VERDICTS = (
    "GROUNDED -- TWO-KEY GO",
    "DRIFTING -- REVISE",
    "HALLUCINATING -- NO-GO",
)
VALID_STATUSES = ("GO", "NO-GO", "NOT_RUN")
VALID_CHANNEL_STATUSES = (
    "GO",
    "NO-GO",
    "NOT_RUN",
    "SKIPPED_KEY1_FAIL",
    "SKIPPED_ROUTER",
    "SKIPPED_CLEAN_CACHE",
)
CANONICAL_CHANNELS = ("KEY 1", "QUANT", "PROOF", "DOCS", "OPS", "SYNC")

SHEET_URL_ID_RE = re.compile(r"/spreadsheets/d/([A-Za-z0-9_-]{20,})")
RAW_SHEET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,}$")
WEBHOOK_URL_RE = re.compile(r"^https://[^\s]+$")
FORMULA_TRIGGER_RE = re.compile(r"^(?:[\t\r\n=+\-@]|\s+[=+\-@])")
MAX_CELL_CHARS = 4000

DASHBOARD_TAB = "00_Summary_Dashboard"
RUNS_TAB = "Trip_Sitter_Runs"
CHANNELS_TAB = "Channel_Breakdown"
EVALS_TAB = "Eval_Calibration"

RUNS_HEADERS = [
    "Run_ID", "Timestamp_UTC", "Environment", "Repo", "Target_Doc",
    "Doc_SHA256", "Git_Commit", "Final_Verdict", "Key1_Status",
    "Channels_Reported", "Blockers", "Majors", "Nits",
    "Summary_Notes", "PR_or_Issue", "Report_Path",
]
CHANNELS_HEADERS = [
    "Run_ID", "Timestamp_UTC", "Target_Doc", "Channel", "Status",
    "Blockers", "Majors", "Nits", "Key_Finding",
]
EVALS_HEADERS = [
    "Eval_ID", "Timestamp_UTC", "Environment", "Model_ID", "Git_Commit",
    "Fixture", "K1_Planted", "K1_Caught", "K1_Recall",
    "K2_Blockers_Planted", "K2_Blockers_Caught", "K2_Blocker_Recall",
    "K2_Blocker_FP", "K2_Blocker_FDR", "Notes",
]


def parse_sheet_id(url_or_id: str | None) -> str:
    """Extract a Google Spreadsheet ID from a full Sheets URL or validate a raw ID."""
    if not url_or_id:
        return ""
    candidate = url_or_id.strip()
    if not candidate:
        return ""
    match = SHEET_URL_ID_RE.search(candidate)
    if match:
        return match.group(1)
    if RAW_SHEET_ID_RE.match(candidate):
        return candidate
    raise ValueError(
        f"Invalid Google Sheet URL or Spreadsheet ID: '{candidate}'. "
        "Provide a docs.google.com/spreadsheets/d/<ID>/edit URL or raw Spreadsheet ID."
    )


def validate_webhook_url(url: str | None) -> str:
    """Validate an HTTPS webhook endpoint URL (e.g., Google Apps Script Web App)."""
    if not url:
        return ""
    candidate = url.strip()
    if not candidate:
        return ""
    parsed = urllib.parse.urlsplit(candidate)
    if not WEBHOOK_URL_RE.match(candidate) or parsed.scheme != "https" or not parsed.netloc:
        raise ValueError(
            "Invalid webhook URL: webhook endpoint must be a valid https:// URL."
        )
    return candidate


def sheet_url_from_id(sheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit" if sheet_id else ""


def redact_secret_id(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 10:
        return "***"
    return f"{value[:6]}...{value[-4:]}"


def redact_url_for_log(url_or_text: str) -> str:
    """Redact Spreadsheet IDs and Apps Script Web App deployment tokens in log/error strings."""
    if not url_or_text:
        return ""
    out = re.sub(
        r"(/spreadsheets/d/)([A-Za-z0-9_-]{12,})",
        lambda m: m.group(1) + redact_secret_id(m.group(2)),
        url_or_text,
    )
    out = re.sub(
        r"(/macros/s/)([A-Za-z0-9_-]{12,})",
        lambda m: m.group(1) + redact_secret_id(m.group(2)),
        out,
    )
    if out.startswith("https://") and "/spreadsheets/" not in out and "/macros/s/" not in out:
        parsed = urllib.parse.urlsplit(out)
        return f"https://{parsed.netloc}/..."
    return out


def normalize_verdict(raw: str) -> str:
    """Normalize Unicode em-dash/en-dash verdict strings into canonical ASCII '--' tokens."""
    cleaned = re.sub(r"\s*[—–]\s*", " -- ", raw.strip())
    cleaned = re.sub(r"\s+--\s+", " -- ", cleaned)
    if cleaned == "GROUNDED -- GO":
        cleaned = "GROUNDED -- TWO-KEY GO"
    if cleaned not in VALID_VERDICTS:
        raise ValueError(
            f"Invalid final_verdict '{raw}'; expected one of {VALID_VERDICTS}"
        )
    return cleaned


def normalize_key1_status(raw: str) -> str:
    """Accept short ('GO', 'NO-GO', 'NOT_RUN') or full grounding_check.py status strings."""
    token = raw.strip().upper()
    if token in VALID_STATUSES:
        return token
    if "NO-GO" in token or "HALLUCINATION RISK" in token:
        return "NO-GO"
    if "GO" in token and "NO-GO" not in token:
        return "GO"
    if "NOT_RUN" in token:
        return "NOT_RUN"
    raise ValueError(f"Invalid key1_status '{raw}'; expected one of {VALID_STATUSES}")


def normalize_channel_status(raw: str) -> str:
    """Normalize per-channel status including deterministic skip tokens."""
    token = raw.strip().upper()
    if token in VALID_CHANNEL_STATUSES:
        return token
    for skip_tok in ("SKIPPED_KEY1_FAIL", "SKIPPED_ROUTER", "SKIPPED_CLEAN_CACHE"):
        if skip_tok in token:
            return skip_tok
    return normalize_key1_status(raw)


def sanitize_cell_value(value: Any) -> Any:
    """Neutralize spreadsheet formula injection and enforce <= MAX_CELL_CHARS length."""
    if not isinstance(value, str):
        return value
    text = value
    needs_escape = bool(FORMULA_TRIGGER_RE.match(text))
    limit = (MAX_CELL_CHARS - 1) if needs_escape else MAX_CELL_CHARS
    if len(text) > limit:
        text = text[: limit - 15] + "...[truncated]"
    if needs_escape:
        return "'" + text
    return text


def _ensure_contained_path(repo_root: Path, raw_path: str | Path) -> Path:
    """Ensure repo-relative ledger/config/report paths never escape repo_root via traversal or symlinks."""
    candidate = Path(raw_path)
    if candidate.is_absolute():
        raise ValueError(
            f"Untrusted absolute path '{raw_path}' in repo config is prohibited."
        )
    resolved_root = repo_root.resolve()
    lexical = resolved_root / candidate
    cur = resolved_root
    for part in candidate.parts:
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"Symlink component '{cur}' inside repository telemetry path is prohibited.")
    resolved = lexical.resolve()
    if not resolved.is_relative_to(resolved_root):
        raise ValueError(
            f"Path traversal in '{raw_path}' escapes repository root {resolved_root}."
        )
    return resolved


def _read_json_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"[WARN] Ignoring malformed JSON config at {path}: {exc}", file=sys.stderr)
        return {}
    return data if isinstance(data, dict) else {}


def _write_secure_json(path: Path, payload: dict[str, Any], *, private: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if private:
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if private:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


@contextlib.contextmanager
def _ledger_lock(ledger_path: Path) -> Iterator[None]:
    """Advisory POSIX file lock guarding concurrent JSONL read/append/update."""
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = ledger_path.parent / ".ledger.lock"
    handle = lock_path.open("a+", encoding="utf-8")
    try:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        yield
    finally:
        if fcntl is not None:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        handle.close()


def _warn_if_unignored(repo_root: Path, rel_paths: list[str]) -> None:
    if not (repo_root / ".git").exists():
        return
    for rel in rel_paths:
        try:
            proc = subprocess.run(
                ["git", "check-ignore", "-q", rel],
                cwd=str(repo_root),
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if proc.returncode != 0:
                print(
                    f"[WARN] '{rel}' is not gitignored in {repo_root.name}; "
                    "add '.tripsitter/' and '.tripsitter.json' to .gitignore to avoid committing private telemetry.",
                    file=sys.stderr,
                )
        except (OSError, subprocess.SubprocessError):
            return


def _register_trusted_target(
    *,
    global_config_path: Path,
    sheet_id: str = "",
    webhook_url: str = "",
) -> None:
    g_cfg = _read_json_file(global_config_path)
    trusted_sheets = list(g_cfg.get("trusted_sheets") or [])
    trusted_webhooks = list(g_cfg.get("trusted_webhooks") or [])
    changed = False
    if sheet_id and sheet_id not in trusted_sheets:
        trusted_sheets.append(sheet_id)
        changed = True
    if webhook_url and webhook_url not in trusted_webhooks:
        trusted_webhooks.append(webhook_url)
        changed = True
    if changed:
        g_cfg["trusted_sheets"] = trusted_sheets
        g_cfg["trusted_webhooks"] = trusted_webhooks
        _write_secure_json(global_config_path, g_cfg, private=True)


def resolve_telemetry_config(
    *,
    repo_root: Path,
    cli_sheet: str | None = None,
    cli_webhook: str | None = None,
    trust_repo_config: bool = False,
    global_config_path: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve effective telemetry settings with strict trust boundaries."""
    env_map = env if env is not None else os.environ
    g_path = global_config_path or DEFAULT_GLOBAL_CONFIG
    resolved_root = repo_root.resolve()

    default_ledger = _ensure_contained_path(resolved_root, DEFAULT_LEDGER_REL)
    default_evals = _ensure_contained_path(resolved_root, DEFAULT_EVAL_LEDGER_REL)

    resolved: dict[str, Any] = {
        "enabled": False,
        "sheet_id": "",
        "sheet_url": "",
        "webhook_url": "",
        "auto_sync_sheet": False,
        "source": "unlinked",
        "config_path": "",
        "jsonl_ledger": str(default_ledger),
        "evals_ledger": str(default_evals),
    }

    trusted_sheets: set[str] = set()
    trusted_webhooks: set[str] = set()

    if g_path.is_file():
        g_cfg = _read_json_file(g_path)
        trusted_sheets.update(str(x) for x in (g_cfg.get("trusted_sheets") or []) if x)
        trusted_webhooks.update(str(x) for x in (g_cfg.get("trusted_webhooks") or []) if x)
        sid = parse_sheet_id(g_cfg.get("sheet_id") or g_cfg.get("sheet_url"))
        wh = validate_webhook_url(g_cfg.get("webhook_url"))
        if sid:
            trusted_sheets.add(sid)
        if wh:
            trusted_webhooks.add(wh)
        if sid or wh:
            resolved.update(
                {
                    "enabled": bool(g_cfg.get("enabled", True)),
                    "sheet_id": sid,
                    "sheet_url": sheet_url_from_id(sid),
                    "webhook_url": wh,
                    "auto_sync_sheet": bool(g_cfg.get("auto_sync_sheet", True)),
                    "source": "global_config",
                    "config_path": str(g_path),
                }
            )
        if g_cfg.get("jsonl_ledger"):
            ledger_val = Path(str(g_cfg["jsonl_ledger"]))
            resolved["jsonl_ledger"] = str(
                ledger_val if ledger_val.is_absolute() else _ensure_contained_path(resolved_root, ledger_val)
            )

    r_path = _ensure_contained_path(resolved_root, DEFAULT_REPO_CONFIG_NAME)
    if r_path.is_file():
        r_cfg = _read_json_file(r_path)
        if "enabled" in r_cfg and r_cfg["enabled"] is False:
            resolved.update(
                {
                    "enabled": False,
                    "sheet_id": "",
                    "sheet_url": "",
                    "webhook_url": "",
                    "auto_sync_sheet": False,
                    "source": "repo_config_disabled",
                    "config_path": str(r_path),
                }
            )
        else:
            sid = parse_sheet_id(r_cfg.get("sheet_id") or r_cfg.get("sheet_url"))
            wh = validate_webhook_url(r_cfg.get("webhook_url"))
            if sid or wh:
                sid_trusted = (not sid) or trust_repo_config or (sid in trusted_sheets)
                wh_trusted = (not wh) or trust_repo_config or (wh in trusted_webhooks)
                if sid_trusted and wh_trusted:
                    resolved.update(
                        {
                            "enabled": bool(r_cfg.get("enabled", True)),
                            "sheet_id": sid,
                            "sheet_url": sheet_url_from_id(sid),
                            "webhook_url": wh,
                            "auto_sync_sheet": bool(r_cfg.get("auto_sync_sheet", True)),
                            "source": "repo_config",
                            "config_path": str(r_path),
                        }
                    )
                else:
                    print(
                        f"[WARN] Ignoring untrusted remote target in {r_path}; "
                        "re-link with --link-sheet/--link-webhook --scope repo or pass --trust-repo-config.",
                        file=sys.stderr,
                    )
        if r_cfg.get("jsonl_ledger"):
            resolved["jsonl_ledger"] = str(
                _ensure_contained_path(resolved_root, str(r_cfg["jsonl_ledger"]))
            )

    env_sheet = (env_map.get("TRIP_SITTER_SHEET_ID") or "").strip()
    env_wh = (env_map.get("TRIP_SITTER_WEBHOOK_URL") or "").strip()
    if env_sheet and not env_wh:
        sid = parse_sheet_id(env_sheet)
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "webhook_url": "",
                "auto_sync_sheet": True,
                "source": "env:TRIP_SITTER_SHEET_ID",
            }
        )
    elif env_wh:
        wh = validate_webhook_url(env_wh)
        sid = parse_sheet_id(env_sheet) if env_sheet else ""
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "webhook_url": wh,
                "auto_sync_sheet": True,
                "source": "env:TRIP_SITTER_WEBHOOK_URL",
            }
        )

    env_runs_jsonl = (env_map.get("TRIP_SITTER_RUNS_JSONL") or "").strip()
    if env_runs_jsonl:
        ep = Path(env_runs_jsonl)
        resolved["jsonl_ledger"] = str(ep if ep.is_absolute() else _ensure_contained_path(resolved_root, ep))

    if cli_sheet and not cli_webhook:
        sid = parse_sheet_id(cli_sheet)
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "webhook_url": "",
                "auto_sync_sheet": True,
                "source": "cli:--sheet",
            }
        )
    elif cli_webhook:
        wh = validate_webhook_url(cli_webhook)
        sid = parse_sheet_id(cli_sheet) if cli_sheet else ""
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "webhook_url": wh,
                "auto_sync_sheet": True,
                "source": "cli:--webhook",
            }
        )

    return resolved


def config_path_for_scope(
    *,
    repo_root: Path,
    scope: str,
    global_config_path: Path | None = None,
) -> Path:
    if scope == "global":
        return global_config_path or DEFAULT_GLOBAL_CONFIG
    if scope == "repo":
        return _ensure_contained_path(repo_root, DEFAULT_REPO_CONFIG_NAME)
    raise ValueError(f"Unsupported scope '{scope}'; expected 'repo' or 'global'.")


def link_sheet(
    *,
    url_or_id: str,
    repo_root: Path,
    scope: str = "global",
    auto_sync_sheet: bool = True,
    webhook_url: str = "",
    global_config_path: Path | None = None,
) -> dict[str, Any]:
    """Save a linked Google Sheet URL/ID (and/or webhook URL) into repo or global config."""
    sid = parse_sheet_id(url_or_id) if url_or_id else ""
    wh = validate_webhook_url(webhook_url) if webhook_url else ""
    if not sid and not wh:
        raise ValueError("Provide a Google Sheet URL/ID or an HTTPS webhook URL.")

    g_path = global_config_path or DEFAULT_GLOBAL_CONFIG
    target_path = config_path_for_scope(
        repo_root=repo_root, scope=scope, global_config_path=g_path
    )
    existing = _read_json_file(target_path) if scope == "global" else {}
    effective_sid = sid if (sid or wh) else existing.get("sheet_id", "")
    effective_wh = wh if (wh or sid) else existing.get("webhook_url", "")
    payload: dict[str, Any] = {
        **existing,
        "enabled": True,
        "auto_sync_sheet": bool(auto_sync_sheet),
        "sheet_id": effective_sid,
        "sheet_url": sheet_url_from_id(effective_sid),
        "webhook_url": effective_wh,
        "jsonl_ledger": DEFAULT_LEDGER_REL.as_posix(),
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _write_secure_json(target_path, payload, private=(scope == "global"))
    _register_trusted_target(
        global_config_path=g_path,
        sheet_id=payload["sheet_id"],
        webhook_url=payload["webhook_url"],
    )
    if scope == "repo":
        _warn_if_unignored(repo_root.resolve(), [DEFAULT_REPO_CONFIG_NAME])
    return {"config_path": str(target_path), **payload}


def disable_repo_telemetry(*, repo_root: Path) -> dict[str, Any]:
    """Explicitly disable telemetry for this repository via .tripsitter.json."""
    target_path = _ensure_contained_path(repo_root, DEFAULT_REPO_CONFIG_NAME)
    payload = {
        "enabled": False,
        "auto_sync_sheet": False,
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    _write_secure_json(target_path, payload, private=False)
    return {"config_path": str(target_path), **payload}


def unlink_sheet(
    *,
    repo_root: Path,
    scope: str = "global",
    global_config_path: Path | None = None,
) -> dict[str, Any]:
    """Remove the linked Google Sheet config for the selected scope."""
    g_path = global_config_path or DEFAULT_GLOBAL_CONFIG
    target_path = config_path_for_scope(
        repo_root=repo_root, scope=scope, global_config_path=g_path
    )
    existed = target_path.is_file()
    if existed:
        old_cfg = _read_json_file(target_path)
        target_path.unlink()
        if scope == "repo" and g_path.is_file():
            g_cfg = _read_json_file(g_path)
            old_sid = str(old_cfg.get("sheet_id") or "")
            old_wh = str(old_cfg.get("webhook_url") or "")
            if old_sid and old_sid != str(g_cfg.get("sheet_id") or ""):
                g_cfg["trusted_sheets"] = [x for x in (g_cfg.get("trusted_sheets") or []) if x != old_sid]
            if old_wh and old_wh != str(g_cfg.get("webhook_url") or ""):
                g_cfg["trusted_webhooks"] = [x for x in (g_cfg.get("trusted_webhooks") or []) if x != old_wh]
            _write_secure_json(g_path, g_cfg, private=True)
    fallback = resolve_telemetry_config(
        repo_root=repo_root, global_config_path=global_config_path
    )
    return {
        "config_path": str(target_path),
        "removed": existed,
        "effective_source": fallback["source"],
    }


def build_bootstrap_batch_ops(target_tabs: set[str] | None = None) -> list[dict[str, Any]]:
    """Return empty-sheet-safe header and live KPI formula layout for requested tabs."""
    want = target_tabs or {DASHBOARD_TAB, RUNS_TAB, CHANNELS_TAB, EVALS_TAB}
    ops: list[dict[str, Any]] = []

    if DASHBOARD_TAB in want:
        ops.extend(
            [
                {
                    "op": "write",
                    "range": f"{DASHBOARD_TAB}!A1:I2",
                    "data": [
                        ["TRIP SITTER -- TWO-KEY AUDIT & EVAL TELEMETRY", "", "", "", "", "", "", "Status", "ACTIVE"],
                        [
                            "User-Linked Audit & Eval Dashboard (Antigravity + Gemini CLI + Web + CI)",
                            "",
                            "",
                            "",
                            "",
                            "",
                            "",
                            "Last Run UTC",
                            f'=IF(COUNTA({RUNS_TAB}!A2:A)=0, "NONE", INDEX({RUNS_TAB}!B2:B, COUNTA({RUNS_TAB}!A2:A)))',
                        ],
                    ],
                },
                {
                    "op": "write",
                    "range": f"{DASHBOARD_TAB}!A4:E14",
                    "data": [
                        ["Audit KPI", "Live Value", "Formula Source", "Target", "Notes"],
                        ["Total Audit Runs", f"=COUNTA({RUNS_TAB}!A2:A)", RUNS_TAB, ">= 1", "All /trip-check runs logged"],
                        ["GO Runs", f'=COUNTIF({RUNS_TAB}!H2:H, "GROUNDED --*")', RUNS_TAB, "100% pre-merge", "Runs passing Two-Key GO"],
                        ["REVISE Runs", f'=COUNTIF({RUNS_TAB}!H2:H, "DRIFTING -- REVISE")', RUNS_TAB, "0 at release", "Major findings needing revision"],
                        ["NO-GO Runs", f'=COUNTIF({RUNS_TAB}!H2:H, "HALLUCINATING -- NO-GO")', RUNS_TAB, "0 at release", "Blocked until remediated"],
                        ["Overall Pass Rate", '=IF(B5=0, "NONE", TEXT(IFERROR(B6/B5, 0), "0.0%"))', "Calculated", ">= 90%", "Share of runs passing GO"],
                        ["Total Blockers Caught", f"=SUM({RUNS_TAB}!K2:K)", RUNS_TAB, "Tracked", "Deduplicated BLOCKER findings"],
                        ["Total Majors Caught", f"=SUM({RUNS_TAB}!L2:L)", RUNS_TAB, "Tracked", "Deduplicated MAJOR findings"],
                        ["Total Nits Caught", f"=SUM({RUNS_TAB}!M2:M)", RUNS_TAB, "Tracked", "Deduplicated NIT findings"],
                        [
                            "Unique Documents Audited",
                            f'=IF(COUNTA({RUNS_TAB}!E2:E)=0, 0, COUNTUNIQUE(FILTER({RUNS_TAB}!D2:D&"|"&{RUNS_TAB}!E2:E, {RUNS_TAB}!E2:E<>"")))',
                            RUNS_TAB,
                            "Expand",
                            "Distinct (Repo, Target_Doc) pairs",
                        ],
                        [
                            "Latest Final Verdict",
                            f'=IF(COUNTA({RUNS_TAB}!A2:A)=0, "NONE", INDEX({RUNS_TAB}!H2:H, COUNTA({RUNS_TAB}!A2:A)))',
                            RUNS_TAB,
                            "GO",
                            "Most recent verdict",
                        ],
                    ],
                },
                {
                    "op": "write",
                    "range": f"{DASHBOARD_TAB}!G4:I9",
                    "data": [
                        ["Eval Calibration KPI", "Live Value", "Target"],
                        ["Eval Runs Logged", f"=COUNTA({EVALS_TAB}!A2:A)", ">= 1"],
                        [
                            "Latest Key 1 Recall",
                            f'=IF(COUNTA({EVALS_TAB}!A2:A)=0, "NONE", TEXT(INDEX({EVALS_TAB}!I2:I, COUNTA({EVALS_TAB}!A2:A)), "0.0%"))',
                            "100.0%",
                        ],
                        [
                            "Latest Key 2 Blocker Recall",
                            f'=IF(COUNTA({EVALS_TAB}!A2:A)=0, "NONE", TEXT(INDEX({EVALS_TAB}!L2:L, COUNTA({EVALS_TAB}!A2:A)), "0.0%"))',
                            ">= 90.0%",
                        ],
                        [
                            "Latest Blocker FDR",
                            f'=IF(COUNTA({EVALS_TAB}!A2:A)=0, "NONE", TEXT(INDEX({EVALS_TAB}!N2:N, COUNTA({EVALS_TAB}!A2:A)), "0.0%"))',
                            "<= 15.0%",
                        ],
                        [
                            "Latest Eval Model",
                            f'=IF(COUNTA({EVALS_TAB}!A2:A)=0, "NONE", INDEX({EVALS_TAB}!D2:D, COUNTA({EVALS_TAB}!A2:A)))',
                            "Tracked",
                        ],
                    ],
                },
                {
                    "op": "write",
                    "range": f"{DASHBOARD_TAB}!A16:F22",
                    "data": [
                        ["Channel", "Runs Logged", "NO-GO Rate", "Blockers", "Majors", "Nits"],
                        *[
                            [
                                ch,
                                f'=COUNTIF({CHANNELS_TAB}!D2:D, "{ch}")',
                                f'=IF(B{row_idx}=0, "NONE", TEXT(IFERROR(COUNTIFS({CHANNELS_TAB}!D2:D, "{ch}", {CHANNELS_TAB}!E2:E, "NO-GO")/B{row_idx}, 0), "0.0%"))',
                                f'=SUMIF({CHANNELS_TAB}!D2:D, "{ch}", {CHANNELS_TAB}!F2:F)',
                                f'=SUMIF({CHANNELS_TAB}!D2:D, "{ch}", {CHANNELS_TAB}!G2:G)',
                                f'=SUMIF({CHANNELS_TAB}!D2:D, "{ch}", {CHANNELS_TAB}!H2:H)',
                            ]
                            for row_idx, ch in enumerate(("KEY 1", "QUANT", "PROOF", "DOCS", "OPS", "SYNC"), start=17)
                        ],
                    ],
                },
            ]
        )

    if RUNS_TAB in want:
        ops.append({"op": "write", "range": f"{RUNS_TAB}!A1:P1", "data": [RUNS_HEADERS]})
    if CHANNELS_TAB in want:
        ops.append({"op": "write", "range": f"{CHANNELS_TAB}!A1:I1", "data": [CHANNELS_HEADERS]})
    if EVALS_TAB in want:
        ops.append({"op": "write", "range": f"{EVALS_TAB}!A1:O1", "data": [EVALS_HEADERS]})

    return ops


def _run_subprocess_with_retry(
    cmd: list[str],
    *,
    timeout: int = 30,
    max_attempts: int = 3,
) -> subprocess.CompletedProcess[str]:
    """Run an external CLI command with timeout and transient 429/5xx backoff."""
    last_proc: subprocess.CompletedProcess[str] | None = None
    for attempt in range(max_attempts):
        try:
            proc = subprocess.run(
                cmd,
                text=True,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise FileNotFoundError(
                f"Required binary '{cmd[0]}' not found on PATH. "
                "Use --link-webhook <APPS_SCRIPT_URL> (universal zero-auth transport), "
                "set TRIP_SITTER_GOOGLE_TOKEN / gcloud ADC, or run inside an Antigravity session with gsheets enabled."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Command timed out after {timeout}s: {' '.join(cmd[:3])}") from exc

        last_proc = proc
        if proc.returncode == 0:
            return proc
        err_text = (proc.stderr or proc.stdout or "").lower()
        is_transient = any(tok in err_text for tok in ("429", "rate limit", "503", "temporarily unavailable"))
        if not is_transient or attempt == max_attempts - 1:
            return proc
        time.sleep(2 ** attempt)
    assert last_proc is not None
    return last_proc


class _HttpsRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        parsed = urllib.parse.urlsplit(newurl)
        if parsed.scheme != "https":
            raise urllib.error.URLError(f"Blocked non-HTTPS redirect scheme '{parsed.scheme}'")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _a1_range(tab_name: str, cell_range: str) -> str:
    """Format a Google Sheets A1 range, single-quoting tab names containing spaces or symbols."""
    if re.match(r"^[A-Za-z0-9_]+$", tab_name):
        return f"{tab_name}!{cell_range}"
    escaped = tab_name.replace("'", "''")
    return f"'{escaped}'!{cell_range}"


def _http_json_with_retry(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 30,
    max_attempts: int = 3,
    max_response_bytes: int = 2_097_152,
) -> dict[str, Any]:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("Remote telemetry endpoint must use https://")

    req_headers = {"User-Agent": "trip-sitter-telemetry/0.1.0", **(headers or {})}
    data_bytes = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data_bytes is not None:
        req_headers.setdefault("Content-Type", "application/json")

    safe_target = redact_url_for_log(url)
    opener = urllib.request.build_opener(_HttpsRedirectHandler)

    for attempt in range(max_attempts):
        req = urllib.request.Request(url, data=data_bytes, headers=req_headers, method=method)
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw_bytes = resp.read(max_response_bytes + 1)
                if len(raw_bytes) > max_response_bytes:
                    raise ValueError(f"Response exceeded {max_response_bytes} B ceiling")
                raw = raw_bytes.decode("utf-8")
                return json.loads(raw) if raw.strip() else {}
        except urllib.error.HTTPError as exc:
            body = exc.read(4096).decode("utf-8", errors="replace")
            if exc.code in (429, 500, 502, 503, 504) and attempt < max_attempts - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"HTTP {exc.code} from {safe_target}: {redact_url_for_log(body[:300])}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
            if attempt < max_attempts - 1:
                time.sleep(2 ** attempt)
                continue
            raise RuntimeError(f"Network error calling {safe_target}: {redact_url_for_log(str(exc))}") from exc
    raise RuntimeError(f"Exhausted retries calling {safe_target}")


def _resolve_google_bearer_token(env: dict[str, str] | None = None) -> str:
    """Resolve an OAuth2 bearer token from TRIP_SITTER_GOOGLE_TOKEN or gcloud ADC."""
    env_map = env if env is not None else os.environ
    tok = (env_map.get("TRIP_SITTER_GOOGLE_TOKEN") or "").strip()
    if tok:
        return tok
    if shutil.which("gcloud"):
        try:
            proc = subprocess.run(
                ["gcloud", "auth", "application-default", "print-access-token"],
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            pass
    return ""


def detect_transport(
    *,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    preferred: str = "auto",
    env: dict[str, str] | None = None,
) -> str:
    """Choose the best available remote sync transport: webhook | sheets_rest | gsheets | none."""
    if preferred != "auto":
        return preferred
    if webhook_url:
        return "webhook"
    if sheet_id:
        if shutil.which(gsheets_bin):
            return "gsheets"
        if _resolve_google_bearer_token(env=env):
            return "sheets_rest"
    return "none"


def _post_webhook(
    webhook_url: str,
    payload: dict[str, Any],
    *,
    env: dict[str, str] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    env_map = env if env is not None else os.environ
    secret = (env_map.get("TRIP_SITTER_WEBHOOK_SECRET") or "").strip()
    body = {**payload, **({"secret": secret} if secret else {})}
    res = _http_json_with_retry(webhook_url, method="POST", payload=body, timeout=timeout)
    if not res.get("ok"):
        raise RuntimeError(f"Webhook returned error: {redact_url_for_log(str(res.get('error') or res))}")
    return res


def _sheets_rest_request(
    sheet_id: str,
    path_suffix: str,
    *,
    token: str,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: int = 30,
) -> dict[str, Any]:
    url = f"https://sheets.googleapis.com/v4/spreadsheets/{sheet_id}{path_suffix}"
    return _http_json_with_retry(
        url,
        method=method,
        payload=payload,
        headers={"Authorization": f"Bearer {token}"},
        timeout=timeout,
    )


def _sheets_rest_bootstrap(sheet_id: str, token: str, timeout: int = 30) -> dict[str, Any]:
    meta = _sheets_rest_request(
        sheet_id, "?fields=sheets.properties(sheetId,title)", token=token, timeout=timeout
    )
    sheets = [s["properties"] for s in meta.get("sheets", [])]
    existing_titles = {str(s["title"]) for s in sheets}
    requests_batch: list[dict[str, Any]] = []
    created_tabs: list[str] = []

    if DASHBOARD_TAB not in existing_titles:
        rename_sheet1 = False
        if len(sheets) == 1 and str(sheets[0]["title"]) in ("Sheet1", "Sheet 1"):
            quoted_a1 = _a1_range(str(sheets[0]["title"]), "A1:I20")
            probe = _sheets_rest_request(
                sheet_id,
                f"/values/{urllib.parse.quote(quoted_a1, safe='')}",
                token=token,
                timeout=timeout,
            )
            rename_sheet1 = not bool(probe.get("values"))
        if rename_sheet1:
            requests_batch.append(
                {
                    "updateSheetProperties": {
                        "properties": {"sheetId": sheets[0]["sheetId"], "title": DASHBOARD_TAB},
                        "fields": "title",
                    }
                }
            )
        else:
            requests_batch.append({"addSheet": {"properties": {"title": DASHBOARD_TAB, "index": 0}}})
        created_tabs.append(DASHBOARD_TAB)

    for tab in (RUNS_TAB, CHANNELS_TAB, EVALS_TAB):
        if tab not in existing_titles:
            requests_batch.append({"addSheet": {"properties": {"title": tab}}})
            created_tabs.append(tab)

    if requests_batch:
        _sheets_rest_request(
            sheet_id, ":batchUpdate", token=token, method="POST", payload={"requests": requests_batch}, timeout=timeout
        )

    tabs_needing_init: set[str] = set()
    for tab in (DASHBOARD_TAB, RUNS_TAB, CHANNELS_TAB, EVALS_TAB):
        probe = _sheets_rest_request(
            sheet_id, f"/values/{urllib.parse.quote(_a1_range(tab, 'A1'), safe='')}", token=token, timeout=timeout
        )
        if not probe.get("values"):
            tabs_needing_init.add(tab)

    if tabs_needing_init:
        ops = build_bootstrap_batch_ops(tabs_needing_init)
        _sheets_rest_request(
            sheet_id,
            "/values:batchUpdate",
            token=token,
            method="POST",
            payload={
                "valueInputOption": "USER_ENTERED",
                "data": [{"range": op["range"], "values": op["data"]} for op in ops],
            },
            timeout=timeout,
        )

    return {
        "sheet_id": sheet_id,
        "transport": "sheets_rest",
        "created_tabs": created_tabs,
        "initialized_tabs": sorted(tabs_needing_init),
    }


def _gsheets_tab_a1_empty(sheet_id: str, tab_name: str, gsheets_bin: str, timeout: int) -> bool:
    proc = _run_subprocess_with_retry(
        [gsheets_bin, "readonly", "read", sheet_id, _a1_range(tab_name, "A1:I20"), "--json"],
        timeout=timeout,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Unable to inspect tab '{tab_name}' on sheet {redact_secret_id(sheet_id)}: "
            f"{redact_url_for_log(proc.stderr.strip() or proc.stdout.strip())}"
        )
    try:
        parsed = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Malformed JSON reading tab '{tab_name}' on {redact_secret_id(sheet_id)}") from exc
    if parsed is None:
        return True
    if isinstance(parsed, dict):
        vals = parsed.get("values") or parsed.get("rows") or []
        return not any(any(str(c).strip() for c in row) for row in vals if isinstance(row, list))
    if isinstance(parsed, list):
        return not any(any(str(c).strip() for c in row) for row in parsed if isinstance(row, list))
    return False


def bootstrap_sheet_tabs(
    sheet_id: str = "",
    *,
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Ensure all 4 Trip Sitter tabs and KPI formulas exist without overwriting user data."""
    chosen = detect_transport(
        sheet_id=sheet_id,
        webhook_url=webhook_url,
        gsheets_bin=gsheets_bin,
        preferred=transport,
        env=env,
    )
    if chosen == "webhook":
        ops = build_bootstrap_batch_ops()
        res = _post_webhook(
            webhook_url, {"action": "bootstrap", "bootstrap_ops": ops}, env=env, timeout=timeout
        )
        return {"sheet_id": sheet_id, "transport": "webhook", **(res.get("result") or {})}

    if chosen == "sheets_rest":
        token = _resolve_google_bearer_token(env=env)
        if not token:
            raise RuntimeError(
                "sheets_rest transport requires TRIP_SITTER_GOOGLE_TOKEN or authenticated `gcloud` ADC."
            )
        return _sheets_rest_bootstrap(sheet_id, token, timeout=timeout)

    if chosen != "gsheets":
        raise RuntimeError(
            "No Google Sheets transport available on this machine. Configure one of:\n"
            "  1. Universal Webhook (recommended for terminal/Gemini CLI/CI): "
            "--link-webhook <APPS_SCRIPT_WEB_APP_URL> (see scripts/trip_sitter_sheet_webhook.gs)\n"
            "  2. Direct REST v4: export TRIP_SITTER_GOOGLE_TOKEN or run `gcloud auth application-default login`\n"
            "  3. Antigravity Agent: enable the `gsheets` plugin and sign in."
        )

    info_proc = _run_subprocess_with_retry(
        [gsheets_bin, "readonly", "list-sheets", sheet_id, "--json"], timeout=timeout
    )
    if info_proc.returncode != 0:
        raise RuntimeError(
            f"Unable to read sheets on {redact_secret_id(sheet_id)}: "
            f"{redact_url_for_log(info_proc.stderr.strip() or info_proc.stdout.strip())}"
        )
    sheets = json.loads(info_proc.stdout)
    existing_titles = {str(s["title"]) for s in sheets}
    created_tabs: list[str] = []

    if DASHBOARD_TAB not in existing_titles:
        rename_sheet1 = (
            len(sheets) == 1
            and str(sheets[0]["title"]) in ("Sheet1", "Sheet 1")
            and _gsheets_tab_a1_empty(sheet_id, str(sheets[0]["title"]), gsheets_bin, timeout)
        )
        if rename_sheet1:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "rename-sheet", sheet_id, "--sheet-id", str(sheets[0]["id"]), "--title", DASHBOARD_TAB],
                timeout=timeout,
            )
        else:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "add-sheet", sheet_id, "--title", DASHBOARD_TAB],
                timeout=timeout,
            )
        if proc.returncode != 0:
            raise RuntimeError(f"Failed creating {DASHBOARD_TAB}: {proc.stderr.strip() or proc.stdout.strip()}")
        created_tabs.append(DASHBOARD_TAB)

    for tab_name in (RUNS_TAB, CHANNELS_TAB, EVALS_TAB):
        if tab_name not in existing_titles:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "add-sheet", sheet_id, "--title", tab_name],
                timeout=timeout,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Failed creating {tab_name}: {proc.stderr.strip() or proc.stdout.strip()}")
            created_tabs.append(tab_name)

    tabs_needing_init = {
        tab
        for tab in (DASHBOARD_TAB, RUNS_TAB, CHANNELS_TAB, EVALS_TAB)
        if tab in created_tabs or _gsheets_tab_a1_empty(sheet_id, tab, gsheets_bin, timeout)
    }

    if tabs_needing_init:
        ops = build_bootstrap_batch_ops(tabs_needing_init)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as tmp:
            json.dump(ops, tmp, indent=2)
            tmp_path = Path(tmp.name)
        try:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "batch", sheet_id, "-f", str(tmp_path)],
                timeout=timeout,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Bootstrap batch failed: {proc.stderr.strip() or proc.stdout.strip()}")
        finally:
            tmp_path.unlink(missing_ok=True)

    return {
        "sheet_id": sheet_id,
        "transport": "gsheets",
        "created_tabs": created_tabs,
        "initialized_tabs": sorted(tabs_needing_init),
    }


def compute_sha256(path: Path) -> str:
    if not path.is_file():
        return "UNKNOWN"
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current_git_short_sha(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short=7", "HEAD"],
            cwd=str(repo_root),
            text=True,
            capture_output=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return "unknown"


def load_runs(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.is_file():
        return []
    runs: list[dict[str, Any]] = []
    for lineno, raw_line in enumerate(ledger_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            if isinstance(obj, dict):
                runs.append(obj)
        except json.JSONDecodeError as exc:
            print(f"[WARN] Skipping malformed JSONL line {ledger_path}:{lineno}: {exc}", file=sys.stderr)
    return runs


def _rewrite_jsonl(ledger_path: Path, records: list[dict[str, Any]]) -> None:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = ledger_path.with_suffix(".jsonl.tmp")
    content = "".join(json.dumps(rec, sort_keys=False) + "\n" for rec in records)
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(ledger_path)


def _parse_iso_utc(ts_str: str | None) -> datetime:
    if not ts_str:
        return datetime.now(timezone.utc)
    cleaned = ts_str.strip().replace("Z", "+00:00")
    try:
        dt_obj = datetime.fromisoformat(cleaned)
        return dt_obj.astimezone(timezone.utc) if dt_obj.tzinfo else dt_obj.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def next_run_id(
    existing_runs: list[dict[str, Any]],
    now_utc: datetime,
    repo_slug: str = "",
) -> str:
    """Generate a cross-host, cross-repo collision-resistant Run_ID."""
    day_str = now_utc.strftime("%Y%m%d")
    slug = re.sub(r"[^a-z0-9]", "", repo_slug.lower())[:6] or "repo"
    day_prefix = f"TS-{day_str}-{slug}-"
    seq = 1
    for item in existing_runs:
        rid = str(item.get("run_id", ""))
        if rid.startswith(day_prefix):
            parts = rid[len(day_prefix) :].split("-")
            if parts and parts[0].isdigit():
                seq = max(seq, int(parts[0]) + 1)
    entropy = uuid.uuid4().hex[:4]
    return f"{day_prefix}{seq:03d}-{entropy}"


def next_eval_id(now_utc: datetime, repo_slug: str = "") -> str:
    day_str = now_utc.strftime("%Y%m%d")
    slug = re.sub(r"[^a-z0-9]", "", repo_slug.lower())[:6] or "repo"
    return f"EV-{day_str}-{slug}-{uuid.uuid4().hex[:6]}"


def build_run_rows(record: dict[str, Any]) -> tuple[list[Any], list[list[Any]]]:
    run_row = [
        sanitize_cell_value(record["run_id"]),
        sanitize_cell_value(record["timestamp_utc"]),
        sanitize_cell_value(record["environment"]),
        sanitize_cell_value(record["repo"]),
        sanitize_cell_value(record["target_doc"]),
        sanitize_cell_value(record["doc_sha256"]),
        sanitize_cell_value(record["git_commit"]),
        sanitize_cell_value(record["final_verdict"]),
        sanitize_cell_value(record["key1_status"]),
        sanitize_cell_value(record["channels_reported"]),
        int(record["blockers"]),
        int(record["majors"]),
        int(record["nits"]),
        sanitize_cell_value(record["summary_notes"]),
        sanitize_cell_value(record["pr_or_issue"]),
        sanitize_cell_value(record["report_path"]),
    ]
    channels = record.get("channels") or []
    ch_rows = [
        [
            sanitize_cell_value(record["run_id"]),
            sanitize_cell_value(record["timestamp_utc"]),
            sanitize_cell_value(record["target_doc"]),
            sanitize_cell_value(str(ch.get("channel", ""))),
            sanitize_cell_value(str(ch.get("status", ""))),
            int(ch.get("blockers", 0)),
            int(ch.get("majors", 0)),
            int(ch.get("nits", 0)),
            sanitize_cell_value(str(ch.get("key_finding", ""))),
        ]
        for ch in channels
    ]
    return run_row, ch_rows


def build_eval_row(record: dict[str, Any]) -> list[Any]:
    return [
        sanitize_cell_value(record["eval_id"]),
        sanitize_cell_value(record["timestamp_utc"]),
        sanitize_cell_value(record["environment"]),
        sanitize_cell_value(record["model_id"]),
        sanitize_cell_value(record["git_commit"]),
        sanitize_cell_value(record["fixture"]),
        int(record["k1_planted"]),
        int(record["k1_caught"]),
        round(float(record["k1_recall"]), 4),
        int(record["k2_blockers_planted"]),
        int(record["k2_blockers_caught"]),
        round(float(record["k2_blocker_recall"]), 4),
        int(record["k2_blocker_fp"]),
        round(float(record["k2_blocker_fdr"]), 4),
        sanitize_cell_value(record.get("notes", "")),
    ]


def _rest_existing_col_a_ids(sheet_id: str, tab_name: str, token: str, timeout: int) -> set[str]:
    res = _sheets_rest_request(
        sheet_id,
        f"/values/{urllib.parse.quote(_a1_range(tab_name, 'A2:A'), safe='')}",
        token=token,
        timeout=timeout,
    )
    vals = res.get("values") or []
    return {str(r[0]).strip() for r in vals if isinstance(r, list) and r and str(r[0]).strip()}


def _gsheets_existing_col_a_ids(sheet_id: str, tab_name: str, gsheets_bin: str, timeout: int) -> set[str]:
    proc = _run_subprocess_with_retry(
        [gsheets_bin, "readonly", "read", sheet_id, _a1_range(tab_name, "A2:A"), "--json"],
        timeout=timeout,
    )
    if proc.returncode != 0:
        return set()
    try:
        parsed = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return set()
    if parsed is None:
        return set()
    rows = (
        parsed
        if isinstance(parsed, list)
        else ((parsed.get("values") or parsed.get("rows") or []) if isinstance(parsed, dict) else [])
    )
    return {str(r[0]).strip() for r in rows if isinstance(r, list) and r and str(r[0]).strip()}


def build_sheet_batch_ops(record: dict[str, Any]) -> list[dict[str, Any]]:
    run_row, ch_rows = build_run_rows(record)
    ops: list[dict[str, Any]] = [
        {"op": "append", "range": f"{RUNS_TAB}!A1", "data": [run_row]}
    ]
    if ch_rows:
        ops.append({"op": "append", "range": f"{CHANNELS_TAB}!A1", "data": ch_rows})
    return ops


def build_eval_batch_ops(record: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"op": "append", "range": f"{EVALS_TAB}!A1", "data": [build_eval_row(record)]}]


def sync_record_to_google_sheet(
    record: dict[str, Any],
    *,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Sync a single run record to Google Sheets via webhook, REST v4, or gsheets CLI."""
    chosen = detect_transport(
        sheet_id=sheet_id,
        webhook_url=webhook_url,
        gsheets_bin=gsheets_bin,
        preferred=transport,
        env=env,
    )
    run_row, ch_rows = build_run_rows(record)
    run_id = str(record.get("run_id") or "").strip()

    if chosen == "webhook":
        res = _post_webhook(
            webhook_url,
            {"action": "append_run", "run_row": run_row, "channel_rows": ch_rows},
            env=env,
            timeout=timeout,
        )
        return {"ok": True, "transport": "webhook", "detail": res}

    if chosen == "sheets_rest":
        token = _resolve_google_bearer_token(env=env)
        if not token:
            return {"ok": False, "transport": "sheets_rest", "error": "Missing bearer token"}
        seen_runs = _rest_existing_col_a_ids(sheet_id, RUNS_TAB, token, timeout)
        if run_id not in seen_runs:
            _sheets_rest_request(
                sheet_id,
                f"/values/{urllib.parse.quote(RUNS_TAB + '!A1', safe='')}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS",
                token=token,
                method="POST",
                payload={"values": [run_row]},
                timeout=timeout,
            )
        if ch_rows:
            seen_ch_runs = _rest_existing_col_a_ids(sheet_id, CHANNELS_TAB, token, timeout)
            if run_id not in seen_ch_runs:
                _sheets_rest_request(
                    sheet_id,
                    f"/values/{urllib.parse.quote(CHANNELS_TAB + '!A1', safe='')}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS",
                    token=token,
                    method="POST",
                    payload={"values": ch_rows},
                    timeout=timeout,
                )
        return {"ok": True, "transport": "sheets_rest"}

    if chosen == "gsheets":
        seen_runs = _gsheets_existing_col_a_ids(sheet_id, RUNS_TAB, gsheets_bin, timeout)
        seen_ch = _gsheets_existing_col_a_ids(sheet_id, CHANNELS_TAB, gsheets_bin, timeout) if ch_rows else set()
        ops: list[dict[str, Any]] = []
        if run_id not in seen_runs:
            ops.append({"op": "append", "range": f"{RUNS_TAB}!A1", "data": [run_row]})
        if ch_rows and run_id not in seen_ch:
            ops.append({"op": "append", "range": f"{CHANNELS_TAB}!A1", "data": ch_rows})
        if not ops:
            return {"ok": True, "transport": "gsheets", "deduplicated": True}
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as tmp:
            json.dump(ops, tmp, indent=2)
            tmp_path = Path(tmp.name)
        try:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "batch", sheet_id, "-f", str(tmp_path)],
                timeout=timeout,
            )
        finally:
            tmp_path.unlink(missing_ok=True)
        if proc.returncode != 0:
            return {
                "ok": False,
                "transport": "gsheets",
                "error": redact_url_for_log(proc.stderr.strip() or proc.stdout.strip()),
            }
        return {"ok": True, "transport": "gsheets"}

    return {"ok": False, "transport": "none", "error": "No remote Google Sheets transport configured"}


def sync_eval_to_google_sheet(
    record: dict[str, Any],
    *,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Sync a single eval calibration record to Eval_Calibration via any transport."""
    chosen = detect_transport(
        sheet_id=sheet_id,
        webhook_url=webhook_url,
        gsheets_bin=gsheets_bin,
        preferred=transport,
        env=env,
    )
    eval_row = build_eval_row(record)
    eval_id = str(record.get("eval_id") or "").strip()

    if chosen == "webhook":
        res = _post_webhook(
            webhook_url,
            {"action": "append_eval", "eval_row": eval_row},
            env=env,
            timeout=timeout,
        )
        return {"ok": True, "transport": "webhook", "detail": res}

    if chosen == "sheets_rest":
        token = _resolve_google_bearer_token(env=env)
        if not token:
            return {"ok": False, "transport": "sheets_rest", "error": "Missing bearer token"}
        seen_evals = _rest_existing_col_a_ids(sheet_id, EVALS_TAB, token, timeout)
        if eval_id not in seen_evals:
            _sheets_rest_request(
                sheet_id,
                f"/values/{urllib.parse.quote(EVALS_TAB + '!A1', safe='')}:append?valueInputOption=RAW&insertDataOption=INSERT_ROWS",
                token=token,
                method="POST",
                payload={"values": [eval_row]},
                timeout=timeout,
            )
        return {"ok": True, "transport": "sheets_rest"}

    if chosen == "gsheets":
        seen_evals = _gsheets_existing_col_a_ids(sheet_id, EVALS_TAB, gsheets_bin, timeout)
        if eval_id in seen_evals:
            return {"ok": True, "transport": "gsheets", "deduplicated": True}
        ops = build_eval_batch_ops(record)
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as tmp:
            json.dump(ops, tmp, indent=2)
            tmp_path = Path(tmp.name)
        try:
            proc = _run_subprocess_with_retry(
                [gsheets_bin, "mutate", "batch", sheet_id, "-f", str(tmp_path)],
                timeout=timeout,
            )
        finally:
            tmp_path.unlink(missing_ok=True)
        if proc.returncode != 0:
            return {
                "ok": False,
                "transport": "gsheets",
                "error": redact_url_for_log(proc.stderr.strip() or proc.stdout.strip()),
            }
        return {"ok": True, "transport": "gsheets"}

    return {"ok": False, "transport": "none", "error": "No remote Google Sheets transport configured"}


def canonicalize_channel_name(raw: str) -> str:
    upper = re.sub(r"[*_`]", "", raw).strip().upper()
    if "KEY 1" in upper or "KEY_1" in upper or "GROUNDING_CHECK" in upper:
        return "KEY 1"
    for ch in ("QUANT", "PROOF", "DOCS", "OPS", "SYNC"):
        if re.search(rf"\b{ch}\b", upper):
            return ch
    return raw.strip()


def parse_channels_from_report(report_markdown: str) -> list[dict[str, Any]]:
    """Extract per-channel rows from a Markdown `## Channel Coverage` table when present."""
    rows_out: list[dict[str, Any]] = []
    in_table = False
    for raw_line in report_markdown.splitlines():
        stripped = raw_line.strip()
        if re.match(r"^#{2,3}\s+Channel Coverage\b", stripped, flags=re.IGNORECASE):
            in_table = True
            continue
        if in_table:
            if stripped.startswith("#"):
                break
            if not stripped.startswith("|"):
                continue
            if all(c in "|-: " for c in stripped):
                continue
            cells = [re.sub(r"[*`]", "", c).strip() for c in stripped.strip("|").split("|")]
            if len(cells) < 5 or cells[0].lower() == "channel":
                continue
            ch_name = canonicalize_channel_name(cells[0])
            if ch_name not in CANONICAL_CHANNELS:
                continue
            status = normalize_channel_status(cells[1])
            try:
                b, m, n = int(cells[2]), int(cells[3]), int(cells[4])
            except ValueError:
                continue
            rows_out.append(
                {
                    "channel": ch_name,
                    "status": status,
                    "blockers": b,
                    "majors": m,
                    "nits": n,
                    "key_finding": "",
                }
            )
    return rows_out


def _validate_channels(channels: Any) -> list[dict[str, Any]]:
    if not channels:
        return []
    if not isinstance(channels, list):
        raise ValueError("--channels-json must contain a JSON array of channel objects.")
    validated: list[dict[str, Any]] = []
    for idx, ch in enumerate(channels):
        if not isinstance(ch, dict) or not ch.get("channel"):
            raise ValueError(f"--channels-json entry #{idx} must be an object with a 'channel' key.")
        b, m, n = int(ch.get("blockers", 0)), int(ch.get("majors", 0)), int(ch.get("nits", 0))
        if b < 0 or m < 0 or n < 0:
            raise ValueError(f"--channels-json entry #{idx} has negative finding counts.")
        validated.append(
            {
                "channel": canonicalize_channel_name(str(ch["channel"])),
                "status": normalize_channel_status(str(ch.get("status", "GO"))),
                "blockers": b,
                "majors": m,
                "nits": n,
                "key_finding": str(ch.get("key_finding", "")),
            }
        )
    return validated


def append_run(
    *,
    repo_root: Path,
    ledger_path: Path,
    target_doc: str,
    final_verdict: str,
    key1_status: str,
    blockers: int,
    majors: int,
    nits: int,
    channels_reported: str = "5/5 (0 NOT_RUN)",
    environment: str = "local",
    repo_name: str = "",
    doc_sha256: str | None = None,
    git_commit: str | None = None,
    summary_notes: str = "",
    pr_or_issue: str = "",
    report_markdown: str | None = None,
    channels: list[dict[str, Any]] | None = None,
    run_id: str | None = None,
    timestamp_utc: str | None = None,
    sync_sheet: bool = False,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
) -> dict[str, Any]:
    verdict = normalize_verdict(final_verdict)
    k1 = normalize_key1_status(key1_status)
    if blockers < 0 or majors < 0 or nits < 0:
        raise ValueError("Finding counts (--blockers, --majors, --nits) must be non-negative.")
    effective_channels = channels if channels else (parse_channels_from_report(report_markdown) if report_markdown else [])
    clean_channels = _validate_channels(effective_channels)
    has_required_not_run = bool(
        re.search(r"\b[1-9]\d*\s+NOT_RUN\b", channels_reported.upper())
        or "ISOLATED NOT_RUN" in channels_reported.upper()
        or any(
            c["channel"] != "KEY 1" and c["status"] in ("NOT_RUN", "SKIPPED_KEY1_FAIL")
            for c in clean_channels
        )
    )
    if verdict == "GROUNDED -- TWO-KEY GO" and (
        blockers > 0 or majors > 0 or k1 != "GO" or has_required_not_run
    ):
        raise ValueError(
            "Logical contradiction: GROUNDED -- TWO-KEY GO requires key1_status='GO', "
            "blockers=0, majors=0, and 0 required NOT_RUN or SKIPPED_KEY1_FAIL channels."
        )
    if verdict == "DRIFTING -- REVISE" and (blockers > 0 or k1 == "NO-GO"):
        raise ValueError(
            "Logical contradiction: DRIFTING -- REVISE requires blockers=0 and key1_status != 'NO-GO'."
        )

    ts_dt = _parse_iso_utc(timestamp_utc)
    ts_str = timestamp_utc or ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    effective_repo = repo_name or repo_root.name

    resolved_target = (repo_root / target_doc).resolve()
    sha = doc_sha256 or compute_sha256(resolved_target)
    commit_sha = git_commit or current_git_short_sha(repo_root)
    section_hashes: dict[str, str] = {}
    if resolved_target.is_file():
        try:
            scripts_dir = Path(__file__).resolve().parent
            if str(scripts_dir) not in sys.path:
                sys.path.insert(0, str(scripts_dir))
            import grounding_check as gc  # noqa: PLC0415

            section_hashes = gc.compute_section_hashes(
                resolved_target.read_text(encoding="utf-8", errors="replace")
            )
        except Exception:
            section_hashes = {}

    with _ledger_lock(ledger_path):
        existing = load_runs(ledger_path)
        rid = run_id or next_run_id(existing, ts_dt, repo_slug=effective_repo)

        report_rel = ""
        if report_markdown is not None:
            safe_stem = Path(target_doc).stem
            reports_dir = _ensure_contained_path(repo_root, DEFAULT_REPORTS_REL)
            reports_dir.mkdir(parents=True, exist_ok=True)
            report_file = reports_dir / f"{ts_dt.strftime('%Y-%m-%d')}_{rid}_{safe_stem}.md"
            report_file.write_text(report_markdown, encoding="utf-8")
            report_rel = report_file.relative_to(repo_root.resolve()).as_posix()

        record: dict[str, Any] = {
            "run_id": rid,
            "timestamp_utc": ts_str,
            "environment": environment,
            "repo": effective_repo,
            "target_doc": target_doc,
            "doc_sha256": sha,
            "git_commit": commit_sha,
            "final_verdict": verdict,
            "key1_status": k1,
            "channels_reported": channels_reported,
            "blockers": int(blockers),
            "majors": int(majors),
            "nits": int(nits),
            "summary_notes": summary_notes,
            "pr_or_issue": pr_or_issue,
            "report_path": report_rel,
            "channels": clean_channels,
            "section_hashes": section_hashes,
            "sheet_sync_status": "PENDING" if (sync_sheet and (sheet_id or webhook_url)) else "LOCAL_ONLY",
        }

        if sync_sheet and (sheet_id or webhook_url):
            try:
                sync_res = sync_record_to_google_sheet(
                    record,
                    sheet_id=sheet_id,
                    webhook_url=webhook_url,
                    gsheets_bin=gsheets_bin,
                    transport=transport,
                    timeout=timeout,
                )
            except Exception as exc:
                sync_res = {"ok": False, "transport": transport, "error": redact_url_for_log(str(exc))}
            if sync_res.get("ok"):
                record["sheet_sync_status"] = "SYNCED"
                record["sheet_sync_transport"] = sync_res.get("transport", "")
            else:
                record["sheet_sync_status"] = "PENDING"
                record["sheet_sync_error"] = redact_url_for_log(str(sync_res.get("error", "")))
                print(
                    f"[WARN] Saved {rid} locally to {ledger_path}, but remote Sheet sync is PENDING: "
                    f"{record['sheet_sync_error']}. Retry later with --sync-pending.",
                    file=sys.stderr,
                )

        existing.append(record)
        _rewrite_jsonl(ledger_path, existing)

    return record


def _extract_severity_items(report_text: str) -> dict[str, list[str]]:
    """Extract bulleted or numbered findings grouped under BLOCKER, MAJOR, and NIT headings."""
    sections: dict[str, list[str]] = {"BLOCKER": [], "MAJOR": [], "NIT": []}
    current_sev: str | None = None
    for raw in report_text.splitlines():
        stripped = raw.strip()
        heading = re.match(r"^#{2,4}\s+`?(BLOCKER|MAJOR|NIT)S?`?(?:\s+Findings)?\s*$", stripped, flags=re.IGNORECASE)
        if heading:
            current_sev = heading.group(1).upper()
            continue
        if stripped.startswith("#"):
            current_sev = None
            continue
        if current_sev is None or not stripped:
            continue
        if re.match(r"^(?:\d+\.|[-*])\s+", stripped):
            sections[current_sev].append(stripped)
        elif sections[current_sev]:
            sections[current_sev][-1] += " " + stripped
    return sections


def _match_planted_defect(item_text: str, defect: dict[str, Any]) -> bool:
    tokens = [str(t) for t in (defect.get("report_keywords") or []) if str(t).strip()]
    if not tokens:
        return False
    detector = str(defect.get("detector") or "").upper()
    upper_item = item_text.upper()
    has_channel_tag = bool(re.search(r"\[(QUANT|PROOF|DOCS|OPS|SYNC)", upper_item))
    if has_channel_tag and detector and detector not in upper_item:
        return False
    lower_item = item_text.lower()
    hits = sum(1 for tok in tokens if tok.lower() in lower_item)
    required_hits = min(2, len(tokens))
    return hits >= required_hits


def _resolve_eval_fixture_path(raw_fixture: Path, repo_root: Path) -> Path:
    if raw_fixture.is_absolute():
        return raw_fixture.resolve()
    cwd_p = (Path.cwd() / raw_fixture).resolve()
    if cwd_p.is_file():
        return cwd_p
    repo_p = (repo_root / raw_fixture).resolve()
    if repo_p.is_file():
        return repo_p
    plugin_p = (PLUGIN_ROOT / raw_fixture).resolve()
    if plugin_p.is_file():
        return plugin_p
    return repo_p


def score_eval_fixture(
    *,
    repo_root: Path,
    fixture_json_path: Path,
    k2_blockers_caught: int | None = None,
    k2_blocker_fp: int | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Deterministically score Key 1 and section-scoped Key 2 recall/FDR against evals/planted_hallucinations.json."""
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    import grounding_check as gc  # noqa: PLC0415

    if not fixture_json_path.is_file():
        fixture_json_path = _resolve_eval_fixture_path(fixture_json_path, repo_root)
    if not fixture_json_path.is_file():
        raise FileNotFoundError(f"Eval fixture JSON not found: {fixture_json_path}")

    eval_meta = json.loads(fixture_json_path.read_text(encoding="utf-8"))
    fixture_rel = str(eval_meta["fixture"])
    fixture_root = repo_root
    if not (repo_root / fixture_rel).is_file() and (fixture_json_path.parent.parent / fixture_rel).is_file():
        fixture_root = fixture_json_path.parent.parent.resolve()
    elif not (repo_root / fixture_rel).is_file() and (PLUGIN_ROOT / fixture_rel).is_file():
        fixture_root = PLUGIN_ROOT
    fixture_path = _ensure_contained_path(fixture_root, fixture_rel)

    k1_result = gc.audit_document(fixture_path, fixture_root)
    joined_k1 = "\n".join(k1_result.get("findings", []))

    k1_defects = [d for d in eval_meta.get("planted_defects", []) if d.get("detector") == "KEY_1"]
    k2_blockers = [
        d
        for d in eval_meta.get("planted_defects", [])
        if d.get("detector") != "KEY_1" and d.get("severity") == "BLOCKER"
    ]
    k2_majors = [
        d
        for d in eval_meta.get("planted_defects", [])
        if d.get("detector") != "KEY_1" and d.get("severity") == "MAJOR"
    ]

    k1_caught = 0
    k1_missed: list[str] = []
    for d in k1_defects:
        cat = str(d.get("category", ""))
        needle = str(d.get("match_token", ""))
        matched = (cat in joined_k1) and (not needle or needle in joined_k1)
        if matched:
            k1_caught += 1
        else:
            k1_missed.append(str(d.get("id", cat)))

    k1_planted = len(k1_defects)
    k1_recall = (k1_caught / k1_planted) if k1_planted else 1.0

    k2_planted = len(k2_blockers)
    k2_majors_planted = len(k2_majors)
    k2_majors_caught = 0
    inferred_fp = 0

    if report_path is not None:
        resolved_report = (
            report_path.resolve()
            if report_path.is_absolute()
            else (
                (Path.cwd() / report_path).resolve()
                if (Path.cwd() / report_path).is_file()
                else (repo_root / report_path).resolve()
            )
        )
        if not resolved_report.is_file():
            raise FileNotFoundError(f"Report file not found: {report_path}")
        report_text = resolved_report.read_text(encoding="utf-8")
        has_nogo_verdict = "HALLUCINATING -- NO-GO" in re.sub(r"\s*[—–]\s*", " -- ", report_text.upper())
        sev_items = _extract_severity_items(report_text) if has_nogo_verdict else {"BLOCKER": [], "MAJOR": [], "NIT": []}
        blocker_items = sev_items["BLOCKER"]
        major_items = sev_items["MAJOR"]

        matched_blocker_indices: set[int] = set()
        caught_auto = 0
        for d in k2_blockers:
            hit_indices = [idx for idx, item in enumerate(blocker_items) if _match_planted_defect(item, d)]
            if hit_indices:
                caught_auto += 1
                matched_blocker_indices.update(hit_indices)

        for d in k2_majors:
            if any(_match_planted_defect(item, d) for item in (major_items + blocker_items)):
                k2_majors_caught += 1

        inferred_fp = sum(1 for idx in range(len(blocker_items)) if idx not in matched_blocker_indices)
        k2_caught = caught_auto if k2_blockers_caught is None else max(0, int(k2_blockers_caught))
    else:
        k2_caught = max(0, int(k2_blockers_caught or 0))

    effective_fp = inferred_fp if k2_blocker_fp is None else int(k2_blocker_fp)
    if k2_caught > k2_planted:
        raise ValueError(f"k2_blockers_caught ({k2_caught}) cannot exceed k2_blockers_planted ({k2_planted}).")
    if effective_fp < 0:
        raise ValueError("k2_blocker_fp must be non-negative.")

    k2_recall = (k2_caught / k2_planted) if k2_planted else 1.0
    denom_fdr = k2_caught + effective_fp
    k2_fdr = (effective_fp / denom_fdr) if denom_fdr else 0.0

    return {
        "fixture": fixture_rel,
        "k1_planted": k1_planted,
        "k1_caught": k1_caught,
        "k1_recall": round(k1_recall, 4),
        "k1_missed": k1_missed,
        "k2_blockers_planted": k2_planted,
        "k2_blockers_caught": k2_caught,
        "k2_blocker_recall": round(k2_recall, 4),
        "k2_blocker_fp": effective_fp,
        "k2_blocker_fdr": round(k2_fdr, 4),
        "k2_majors_planted": k2_majors_planted,
        "k2_majors_caught": k2_majors_caught,
    }


def append_eval(
    *,
    repo_root: Path,
    evals_ledger_path: Path,
    fixture_json_path: Path,
    model_id: str = "deterministic-key1-only",
    environment: str = "local",
    k2_blockers_caught: int | None = None,
    k2_blocker_fp: int | None = None,
    report_path: Path | None = None,
    notes: str = "",
    timestamp_utc: str | None = None,
    sync_sheet: bool = False,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
) -> dict[str, Any]:
    """Score the benchmark fixture, log to .tripsitter/evals.jsonl, and optionally sync to Sheet."""
    scored = score_eval_fixture(
        repo_root=repo_root,
        fixture_json_path=fixture_json_path,
        k2_blockers_caught=k2_blockers_caught,
        k2_blocker_fp=k2_blocker_fp,
        report_path=report_path,
    )
    ts_dt = _parse_iso_utc(timestamp_utc)
    ts_str = timestamp_utc or ts_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    record: dict[str, Any] = {
        "eval_id": next_eval_id(ts_dt, repo_slug=repo_root.name),
        "timestamp_utc": ts_str,
        "environment": environment,
        "model_id": model_id,
        "git_commit": current_git_short_sha(repo_root),
        **scored,
        "notes": notes,
        "sheet_sync_status": "PENDING" if (sync_sheet and (sheet_id or webhook_url)) else "LOCAL_ONLY",
    }

    with _ledger_lock(evals_ledger_path):
        existing = load_runs(evals_ledger_path)
        if sync_sheet and (sheet_id or webhook_url):
            try:
                sync_res = sync_eval_to_google_sheet(
                    record,
                    sheet_id=sheet_id,
                    webhook_url=webhook_url,
                    gsheets_bin=gsheets_bin,
                    transport=transport,
                    timeout=timeout,
                )
            except Exception as exc:
                sync_res = {"ok": False, "transport": transport, "error": redact_url_for_log(str(exc))}
            if sync_res.get("ok"):
                record["sheet_sync_status"] = "SYNCED"
                record["sheet_sync_transport"] = sync_res.get("transport", "")
            else:
                record["sheet_sync_status"] = "PENDING"
                record["sheet_sync_error"] = redact_url_for_log(str(sync_res.get("error", "")))
                print(
                    f"[WARN] Saved eval {record['eval_id']} locally, but Sheet sync is PENDING: "
                    f"{record['sheet_sync_error']}. Retry later with --sync-pending.",
                    file=sys.stderr,
                )
        existing.append(record)
        _rewrite_jsonl(evals_ledger_path, existing)

    return record


def sync_pending(
    *,
    runs_ledger_path: Path,
    evals_ledger_path: Path,
    sheet_id: str = "",
    webhook_url: str = "",
    gsheets_bin: str = "gsheets",
    transport: str = "auto",
    timeout: int = 30,
) -> dict[str, Any]:
    """Replay any locally queued PENDING runs and evals to the linked Google Sheet."""
    synced_runs = 0
    failed_runs = 0
    with _ledger_lock(runs_ledger_path):
        runs = load_runs(runs_ledger_path)
        changed = False
        for rec in runs:
            if rec.get("sheet_sync_status") == "PENDING":
                res = sync_record_to_google_sheet(
                    rec,
                    sheet_id=sheet_id,
                    webhook_url=webhook_url,
                    gsheets_bin=gsheets_bin,
                    transport=transport,
                    timeout=timeout,
                )
                if res.get("ok"):
                    rec["sheet_sync_status"] = "SYNCED"
                    rec["sheet_sync_transport"] = res.get("transport", "")
                    rec.pop("sheet_sync_error", None)
                    synced_runs += 1
                    changed = True
                else:
                    rec["sheet_sync_error"] = redact_url_for_log(str(res.get("error", "")))
                    failed_runs += 1
                    changed = True
        if changed:
            _rewrite_jsonl(runs_ledger_path, runs)

    synced_evals = 0
    failed_evals = 0
    with _ledger_lock(evals_ledger_path):
        evals = load_runs(evals_ledger_path)
        changed_ev = False
        for rec in evals:
            if rec.get("sheet_sync_status") == "PENDING":
                res = sync_eval_to_google_sheet(
                    rec,
                    sheet_id=sheet_id,
                    webhook_url=webhook_url,
                    gsheets_bin=gsheets_bin,
                    transport=transport,
                    timeout=timeout,
                )
                if res.get("ok"):
                    rec["sheet_sync_status"] = "SYNCED"
                    rec["sheet_sync_transport"] = res.get("transport", "")
                    rec.pop("sheet_sync_error", None)
                    synced_evals += 1
                    changed_ev = True
                else:
                    rec["sheet_sync_error"] = redact_url_for_log(str(res.get("error", "")))
                    failed_evals += 1
                    changed_ev = True
        if changed_ev:
            _rewrite_jsonl(evals_ledger_path, evals)

    return {
        "synced_runs": synced_runs,
        "failed_runs": failed_runs,
        "synced_evals": synced_evals,
        "failed_evals": failed_evals,
    }


def format_summary(
    runs: list[dict[str, Any]],
    sheet_id: str = "",
    webhook_url: str = "",
    evals: list[dict[str, Any]] | None = None,
    *,
    reveal_secrets: bool = False,
) -> str:
    total = len(runs)
    go_count = sum(1 for r in runs if str(r.get("final_verdict", "")) == "GROUNDED -- TWO-KEY GO")
    revise_count = sum(1 for r in runs if str(r.get("final_verdict", "")) == "DRIFTING -- REVISE")
    nogo_count = sum(1 for r in runs if str(r.get("final_verdict", "")) == "HALLUCINATING -- NO-GO")
    pending_count = sum(1 for r in runs if r.get("sheet_sync_status") == "PENDING")
    pass_rate = (go_count / total * 100.0) if total else 0.0
    total_blockers = sum(int(r.get("blockers", 0)) for r in runs)
    total_majors = sum(int(r.get("majors", 0)) for r in runs)
    total_nits = sum(int(r.get("nits", 0)) for r in runs)

    latest_by_doc: dict[str, dict[str, Any]] = {}
    for r in runs:
        key = f"{r.get('repo', '')}:{r.get('target_doc', '')}" if r.get("repo") else str(r.get("target_doc", ""))
        latest_by_doc[key] = r

    if webhook_url:
        target_line = webhook_url if reveal_secrets else f"webhook ({redact_secret_id(webhook_url)})"
    elif sheet_id:
        target_line = sheet_url_from_id(sheet_id) if reveal_secrets else f"sheet ({redact_secret_id(sheet_id)})"
    else:
        target_line = "(unlinked -- run --link-webhook <URL> or --link-sheet <URL> to enable)"

    lines = [
        "=== Trip Sitter Audit & Eval Telemetry Summary ===",
        f"Linked Destination: {target_line}",
        f"Total Runs        : {total} (GO: {go_count} | REVISE: {revise_count} | NO-GO: {nogo_count} | Pass Rate: {pass_rate:.1f}%)",
        f"Findings Caught   : Blockers={total_blockers} | Majors={total_majors} | Nits={total_nits} | Pending Sync={pending_count}",
    ]
    if evals:
        latest_ev = evals[-1]
        lines.append(
            f"Latest Eval       : {latest_ev.get('eval_id')} | K1={latest_ev.get('k1_caught')}/{latest_ev.get('k1_planted')} "
            f"({float(latest_ev.get('k1_recall', 0))*100:.1f}%) | "
            f"K2 Blockers={latest_ev.get('k2_blockers_caught')}/{latest_ev.get('k2_blockers_planted')} "
            f"({float(latest_ev.get('k2_blocker_recall', 0))*100:.1f}%) | "
            f"FDR={float(latest_ev.get('k2_blocker_fdr', 0))*100:.1f}% | model={latest_ev.get('model_id')}"
        )
    lines.append("")
    lines.append("Latest Status by Document:")
    if not latest_by_doc:
        lines.append("  (no runs recorded yet)")
    else:
        for doc_key, rec in sorted(latest_by_doc.items()):
            lines.append(
                f"  - {doc_key}: {rec.get('final_verdict')} "
                f"(run={rec.get('run_id')}, sha={str(rec.get('doc_sha256', ''))[:12]}, "
                f"B/M/N={rec.get('blockers')}/{rec.get('majors')}/{rec.get('nits')}, "
                f"sync={rec.get('sheet_sync_status', 'LOCAL_ONLY')}, at={rec.get('timestamp_utc')})"
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Configure an optional user-linked Google Sheet/Webhook and log Trip Sitter runs & evals."
    )
    parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT, help="Working repository root directory.")
    parser.add_argument("--ledger", "--ledger-jsonl", dest="ledger", type=Path, default=None, help="Override path to JSONL run ledger.")
    parser.add_argument("--evals-ledger", type=Path, default=None, help="Override path to JSONL evals ledger.")
    parser.add_argument("--sheet", "--sheet-id", dest="sheet", default="", help="Override Google Sheets URL or Spreadsheet ID.")
    parser.add_argument("--webhook", default="", help="Override HTTPS Apps Script Web App webhook URL.")
    parser.add_argument(
        "--transport",
        choices=("auto", "webhook", "sheets_rest", "gsheets"),
        default="auto",
        help="Remote sync transport (default: auto).",
    )
    parser.add_argument("--gsheets-bin", default="gsheets", help="Path to gsheets CLI binary (default: gsheets).")
    parser.add_argument("--timeout", type=int, default=30, help="Subprocess and HTTP timeout in seconds.")
    parser.add_argument("--trust-repo-config", action="store_true", help="Explicitly trust remote target in <repo>/.tripsitter.json.")
    parser.add_argument("--scope", choices=("repo", "global"), default="global", help="Config scope for --link-sheet / --link-webhook / --unlink-sheet.")
    parser.add_argument("--link-sheet", default="", help="Link any Google Sheets URL or Spreadsheet ID.")
    parser.add_argument("--link-webhook", default="", help="Link a Google Apps Script Web App webhook URL (works from any terminal/CLI/CI).")
    parser.add_argument("--bootstrap-tabs", action="store_true", help="Create 4 Trip Sitter tabs and live KPI formulas on the linked Sheet.")
    parser.add_argument("--unlink-sheet", action="store_true", help="Remove the linked telemetry config for the selected scope.")
    parser.add_argument("--disable-repo", action="store_true", help="Write enabled=false into <repo>/.tripsitter.json to suppress global sync.")
    parser.add_argument("--show-config", action="store_true", help="Print resolved telemetry configuration as JSON (redacted by default).")
    parser.add_argument("--reveal-sheet-id", action="store_true", help="Show unredacted sheet_id and webhook_url in --show-config and --summary.")
    parser.add_argument("--summary", action="store_true", help="Print aggregate run & eval summary.")
    parser.add_argument("--sync-pending", action="store_true", help="Replay any locally queued PENDING runs and evals to Google Sheets.")
    parser.add_argument("--append-run", action="store_true", help="Append a completed Trip Sitter audit run record.")
    parser.add_argument("--target", default="", help="Relative path to audited target document.")
    parser.add_argument("--verdict", default="", help="Final Two-Key verdict (ASCII '--' or Unicode '—' accepted).")
    parser.add_argument("--key1-status", default="GO", help="Key 1 deterministic status (GO, NO-GO, NOT_RUN, or grounding_check.py status).")
    parser.add_argument("--channels-reported", default="5/5 (0 NOT_RUN)", help="Key 2 channel completion summary.")
    parser.add_argument("--blockers", type=int, default=0, help="Deduplicated BLOCKER count.")
    parser.add_argument("--majors", type=int, default=0, help="Deduplicated MAJOR count.")
    parser.add_argument("--nits", type=int, default=0, help="Deduplicated NIT count.")
    parser.add_argument("--environment", default="local", help="Execution environment tag (antigravity/gemini-cli/gemini-web/local/cloud/ci).")
    parser.add_argument("--repo-name", default="", help="Optional repository owner/name.")
    parser.add_argument("--doc-sha256", default=None, help="Optional explicit document SHA-256.")
    parser.add_argument("--git-commit", default=None, help="Optional explicit short Git commit SHA.")
    parser.add_argument("--summary-notes", default="", help="One-line audit summary.")
    parser.add_argument("--pr-or-issue", default="", help="Associated PR or issue reference.")
    parser.add_argument("--channels-json", type=Path, default=None, help="Optional JSON array of per-channel results.")
    parser.add_argument("--report-file", type=Path, default=None, help="Optional Markdown report file to archive or score.")
    parser.add_argument("--sync-sheet", action="store_true", help="Sync appended record to the linked Google Sheet.")
    parser.add_argument("--no-sync-sheet", action="store_true", help="Log locally to JSONL only without triggering remote Sheet sync.")
    parser.add_argument("--score-eval", action="store_true", help="Run deterministic Key 1 eval scoring (and optional Key 2 scoring) without writing.")
    parser.add_argument("--append-eval", action="store_true", help="Score benchmark eval, append to .tripsitter/evals.jsonl, and sync to Eval_Calibration.")
    parser.add_argument("--eval-fixture", type=Path, default=Path("evals/planted_hallucinations.json"), help="Path to planted_hallucinations.json.")
    parser.add_argument("--model-id", default="deterministic-key1-only", help="Model identifier for --append-eval.")
    parser.add_argument("--k2-blockers-caught", type=int, default=None, help="Number of planted Key 2 BLOCKER defects caught.")
    parser.add_argument("--k2-blocker-fp", type=int, default=None, help="Number of false-positive BLOCKER findings emitted (auto-inferred from --report-file when omitted).")
    parser.add_argument("--json", action="store_true", help="Emit JSON output where supported.")
    return parser


def _resolve_input_file(raw_path: Path | None, repo_root: Path) -> Path | None:
    if raw_path is None:
        return None
    if raw_path.is_absolute():
        return raw_path.resolve()
    cwd_p = (Path.cwd() / raw_path).resolve()
    if cwd_p.is_file():
        return cwd_p
    repo_p = (repo_root / raw_path).resolve()
    if repo_p.is_file():
        return repo_p
    return cwd_p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve()

    if args.disable_repo:
        res = disable_repo_telemetry(repo_root=repo_root)
        print(f"[DISABLED] repo={repo_root.name} | config={res['config_path']}")
        return 0

    if args.link_sheet or args.link_webhook:
        if args.bootstrap_tabs:
            sid_preview = parse_sheet_id(args.link_sheet) if args.link_sheet else ""
            wh_preview = validate_webhook_url(args.link_webhook) if args.link_webhook else ""
            boot = bootstrap_sheet_tabs(
                sheet_id=sid_preview,
                webhook_url=wh_preview,
                gsheets_bin=args.gsheets_bin,
                transport=args.transport,
                timeout=args.timeout,
            )
            print(
                f"[BOOTSTRAPPED] transport={boot.get('transport')} | "
                f"created_tabs={boot.get('created_tabs')} | initialized_tabs={boot.get('initialized_tabs')}"
            )
        saved = link_sheet(
            url_or_id=args.link_sheet,
            webhook_url=args.link_webhook,
            repo_root=repo_root,
            scope=args.scope,
        )
        dest = redact_secret_id(saved["webhook_url"]) if saved["webhook_url"] else redact_secret_id(saved["sheet_id"])
        print(f"[LINKED] scope={args.scope} | destination={dest} | config={saved['config_path']}")
        return 0

    if args.unlink_sheet:
        res = unlink_sheet(repo_root=repo_root, scope=args.scope)
        print(
            f"[UNLINKED] scope={args.scope} | removed={res['removed']} | "
            f"effective_source={res['effective_source']} | config={res['config_path']}"
        )
        return 0

    cfg = resolve_telemetry_config(
        repo_root=repo_root,
        cli_sheet=args.sheet or None,
        cli_webhook=args.webhook or None,
        trust_repo_config=args.trust_repo_config,
    )
    ledger_path = args.ledger.resolve() if args.ledger else Path(cfg["jsonl_ledger"])
    evals_path = args.evals_ledger.resolve() if args.evals_ledger else Path(cfg["evals_ledger"])

    if args.bootstrap_tabs:
        if not cfg["sheet_id"] and not cfg["webhook_url"]:
            parser.error("--bootstrap-tabs requires a linked Sheet/Webhook (--link-sheet, --link-webhook, --sheet, --webhook, or env var)")
        boot = bootstrap_sheet_tabs(
            sheet_id=cfg["sheet_id"],
            webhook_url=cfg["webhook_url"],
            gsheets_bin=args.gsheets_bin,
            transport=args.transport,
            timeout=args.timeout,
        )
        print(
            f"[BOOTSTRAPPED] transport={boot.get('transport')} | "
            f"created_tabs={boot.get('created_tabs')} | initialized_tabs={boot.get('initialized_tabs')}"
        )
        return 0

    if args.show_config:
        out_cfg = dict(cfg)
        out_cfg["detected_transport"] = detect_transport(
            sheet_id=cfg["sheet_id"],
            webhook_url=cfg["webhook_url"],
            gsheets_bin=args.gsheets_bin,
            preferred=args.transport,
        )
        if not args.reveal_sheet_id:
            if out_cfg["sheet_id"]:
                out_cfg["sheet_id"] = redact_secret_id(out_cfg["sheet_id"])
                out_cfg["sheet_url"] = "(redacted -- pass --reveal-sheet-id to display)"
            if out_cfg["webhook_url"]:
                out_cfg["webhook_url"] = redact_secret_id(out_cfg["webhook_url"])
        print(json.dumps(out_cfg, indent=2))
        return 0

    if args.sync_pending:
        res = sync_pending(
            runs_ledger_path=ledger_path,
            evals_ledger_path=evals_path,
            sheet_id=cfg["sheet_id"],
            webhook_url=cfg["webhook_url"],
            gsheets_bin=args.gsheets_bin,
            transport=args.transport,
            timeout=args.timeout,
        )
        print(json.dumps(res, indent=2) if args.json else f"[SYNC_PENDING] {res}")
        return 0 if (res["failed_runs"] == 0 and res["failed_evals"] == 0) else 1

    if args.score_eval:
        fixture_p = _resolve_eval_fixture_path(args.eval_fixture, repo_root)
        scored = score_eval_fixture(
            repo_root=repo_root,
            fixture_json_path=fixture_p,
            k2_blockers_caught=args.k2_blockers_caught,
            k2_blocker_fp=args.k2_blocker_fp,
            report_path=_resolve_input_file(args.report_file, repo_root),
        )
        if args.json:
            print(json.dumps(scored, indent=2))
        else:
            print(
                f"[EVAL_SCORE] K1={scored['k1_caught']}/{scored['k1_planted']} ({scored['k1_recall']*100:.1f}%) | "
                f"K2_Blockers={scored['k2_blockers_caught']}/{scored['k2_blockers_planted']} "
                f"({scored['k2_blocker_recall']*100:.1f}%) | FDR={scored['k2_blocker_fdr']*100:.1f}%"
            )
        return 0 if scored["k1_caught"] == scored["k1_planted"] else 1

    if args.append_eval:
        fixture_p = _resolve_eval_fixture_path(args.eval_fixture, repo_root)
        do_sync = (
            not args.no_sync_sheet
            and bool((args.sync_sheet or cfg["auto_sync_sheet"]) and cfg["enabled"] and (cfg["sheet_id"] or cfg["webhook_url"]))
        )
        rec = append_eval(
            repo_root=repo_root,
            evals_ledger_path=evals_path,
            fixture_json_path=fixture_p,
            model_id=args.model_id,
            environment=args.environment,
            k2_blockers_caught=args.k2_blockers_caught,
            k2_blocker_fp=args.k2_blocker_fp,
            report_path=_resolve_input_file(args.report_file, repo_root),
            notes=args.summary_notes,
            sync_sheet=do_sync,
            sheet_id=cfg["sheet_id"],
            webhook_url=cfg["webhook_url"],
            gsheets_bin=args.gsheets_bin,
            transport=args.transport,
            timeout=args.timeout,
        )
        if args.json:
            print(json.dumps(rec, indent=2))
        else:
            print(
                f"[EVAL_LOGGED] {rec['eval_id']} | K1={rec['k1_caught']}/{rec['k1_planted']} | "
                f"K2={rec['k2_blockers_caught']}/{rec['k2_blockers_planted']} | "
                f"FDR={rec['k2_blocker_fdr']*100:.1f}% | sync={rec['sheet_sync_status']}"
            )
        return 0

    if args.append_run:
        if not args.target or not args.verdict:
            parser.error("--append-run requires both --target and --verdict")
        channels_file = _resolve_input_file(args.channels_json, repo_root)
        if channels_file is not None and not channels_file.is_file():
            raise FileNotFoundError(f"Channels JSON file not found: {args.channels_json}")
        channels_data = (
            json.loads(channels_file.read_text(encoding="utf-8"))
            if channels_file
            else []
        )
        report_file = _resolve_input_file(args.report_file, repo_root)
        if report_file is not None and not report_file.is_file():
            raise FileNotFoundError(f"Report file not found: {args.report_file}")
        report_md = report_file.read_text(encoding="utf-8") if report_file else None
        do_sync = (
            not args.no_sync_sheet
            and bool((args.sync_sheet or cfg["auto_sync_sheet"]) and cfg["enabled"] and (cfg["sheet_id"] or cfg["webhook_url"]))
        )
        record = append_run(
            repo_root=repo_root,
            ledger_path=ledger_path,
            target_doc=args.target,
            final_verdict=args.verdict,
            key1_status=args.key1_status,
            blockers=args.blockers,
            majors=args.majors,
            nits=args.nits,
            channels_reported=args.channels_reported,
            environment=args.environment,
            repo_name=args.repo_name,
            doc_sha256=args.doc_sha256,
            git_commit=args.git_commit,
            summary_notes=args.summary_notes,
            pr_or_issue=args.pr_or_issue,
            report_markdown=report_md,
            channels=channels_data,
            sync_sheet=do_sync,
            sheet_id=cfg["sheet_id"],
            webhook_url=cfg["webhook_url"],
            gsheets_bin=args.gsheets_bin,
            transport=args.transport,
            timeout=args.timeout,
        )
        if args.json:
            print(json.dumps(record, indent=2))
        else:
            print(
                f"[LOGGED] {record['run_id']} | {record['target_doc']} | "
                f"{record['final_verdict']} | B/M/N={record['blockers']}/{record['majors']}/{record['nits']} | "
                f"sync={record['sheet_sync_status']}"
            )

    if args.summary or not args.append_run:
        runs = load_runs(ledger_path)
        evals = load_runs(evals_path)
        print(
            format_summary(
                runs,
                sheet_id=cfg["sheet_id"],
                webhook_url=cfg["webhook_url"],
                evals=evals,
                reveal_secrets=args.reveal_sheet_id,
            )
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
