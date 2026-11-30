#!/usr/bin/env python3
"""Trip Sitter Optional Telemetry Ledger & User-Linked Spreadsheet Config.

Zero hardcoded spreadsheet IDs and zero third-party dependencies (Python 3.11+ stdlib).
Users can optionally link any Google Sheets URL or raw Spreadsheet ID at repository scope
(.tripsitter.json) or global user scope (~/.config/trip-sitter/config.json) so every
/trip-check run across cloud and local projects lands in their own spreadsheet dashboard.

Config resolution precedence (highest to lowest):
  1. Explicit CLI flag: --sheet <GOOGLE_SHEET_URL_OR_ID>
  2. Environment variable: TRIP_SITTER_SHEET_ID (accepts full URL or raw ID)
  3. Repo config: <repo-root>/.tripsitter.json
  4. Global user config: ~/.config/trip-sitter/config.json
  5. Unlinked: skips Google Sheets sync cleanly with zero errors

Examples:
  python3 scripts/telemetry_ledger.py --link-sheet "https://docs.google.com/spreadsheets/d/<ID>/edit" --scope global --bootstrap-tabs
  python3 scripts/telemetry_ledger.py --show-config
  python3 scripts/telemetry_ledger.py --summary
  python3 scripts/telemetry_ledger.py --unlink-sheet --scope global
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_REPO_ROOT = Path.cwd()
DEFAULT_REPO_CONFIG_NAME = ".tripsitter.json"
DEFAULT_LEDGER_REL = Path(".tripsitter/runs.jsonl")
DEFAULT_REPORTS_REL = Path(".tripsitter/reports")
DEFAULT_GLOBAL_CONFIG = Path.home() / ".config" / "trip-sitter" / "config.json"

VALID_VERDICTS = (
    "GROUNDED -- TWO-KEY GO",
    "GROUNDED -- GO",
    "DRIFTING -- REVISE",
    "HALLUCINATING -- NO-GO",
)
VALID_STATUSES = ("GO", "NO-GO", "NOT_RUN")

SHEET_URL_ID_RE = re.compile(r"/spreadsheets/d/([A-Za-z0-9_-]{20,})")
RAW_SHEET_ID_RE = re.compile(r"^[A-Za-z0-9_-]{20,}$")

DASHBOARD_TAB = "00_Summary_Dashboard"
RUNS_TAB = "Trip_Sitter_Runs"
CHANNELS_TAB = "Channel_Breakdown"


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


def sheet_url_from_id(sheet_id: str) -> str:
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/edit" if sheet_id else ""


def _read_json_file(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, dict) else {}


def resolve_telemetry_config(
    *,
    repo_root: Path,
    cli_sheet: str | None = None,
    global_config_path: Path | None = None,
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Resolve effective telemetry settings across CLI, env, repo config, and global config."""
    env_map = env if env is not None else os.environ
    g_path = global_config_path or DEFAULT_GLOBAL_CONFIG

    resolved: dict[str, Any] = {
        "enabled": False,
        "sheet_id": "",
        "sheet_url": "",
        "auto_sync_sheet": False,
        "source": "unlinked",
        "config_path": "",
        "jsonl_ledger": str((repo_root / DEFAULT_LEDGER_REL).resolve()),
    }

    if g_path.is_file():
        g_cfg = _read_json_file(g_path)
        sid = parse_sheet_id(g_cfg.get("sheet_id") or g_cfg.get("sheet_url"))
        if sid:
            resolved.update(
                {
                    "enabled": bool(g_cfg.get("enabled", True)),
                    "sheet_id": sid,
                    "sheet_url": sheet_url_from_id(sid),
                    "auto_sync_sheet": bool(g_cfg.get("auto_sync_sheet", True)),
                    "source": "global_config",
                    "config_path": str(g_path),
                }
            )
        if g_cfg.get("jsonl_ledger"):
            ledger_val = Path(str(g_cfg["jsonl_ledger"]))
            resolved["jsonl_ledger"] = str(
                ledger_val if ledger_val.is_absolute() else (repo_root / ledger_val).resolve()
            )

    r_path = repo_root / DEFAULT_REPO_CONFIG_NAME
    if r_path.is_file():
        r_cfg = _read_json_file(r_path)
        sid = parse_sheet_id(r_cfg.get("sheet_id") or r_cfg.get("sheet_url"))
        if sid:
            resolved.update(
                {
                    "enabled": bool(r_cfg.get("enabled", True)),
                    "sheet_id": sid,
                    "sheet_url": sheet_url_from_id(sid),
                    "auto_sync_sheet": bool(r_cfg.get("auto_sync_sheet", True)),
                    "source": "repo_config",
                    "config_path": str(r_path),
                }
            )
        elif "enabled" in r_cfg and r_cfg["enabled"] is False:
            resolved.update(
                {
                    "enabled": False,
                    "auto_sync_sheet": False,
                    "source": "repo_config_disabled",
                    "config_path": str(r_path),
                }
            )
        if r_cfg.get("jsonl_ledger"):
            ledger_val = Path(str(r_cfg["jsonl_ledger"]))
            resolved["jsonl_ledger"] = str(
                ledger_val if ledger_val.is_absolute() else (repo_root / ledger_val).resolve()
            )

    env_val = (env_map.get("TRIP_SITTER_SHEET_ID") or "").strip()
    if env_val:
        sid = parse_sheet_id(env_val)
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "auto_sync_sheet": True,
                "source": "env:TRIP_SITTER_SHEET_ID",
            }
        )

    if cli_sheet:
        sid = parse_sheet_id(cli_sheet)
        resolved.update(
            {
                "enabled": True,
                "sheet_id": sid,
                "sheet_url": sheet_url_from_id(sid),
                "auto_sync_sheet": True,
                "source": "cli:--sheet",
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
        return repo_root / DEFAULT_REPO_CONFIG_NAME
    raise ValueError(f"Unsupported scope '{scope}'; expected 'repo' or 'global'.")


def link_sheet(
    *,
    url_or_id: str,
    repo_root: Path,
    scope: str = "global",
    auto_sync_sheet: bool = True,
    global_config_path: Path | None = None,
) -> dict[str, Any]:
    """Save a linked Google Sheet URL/ID into repo or global Trip Sitter config."""
    sid = parse_sheet_id(url_or_id)
    target_path = config_path_for_scope(
        repo_root=repo_root, scope=scope, global_config_path=global_config_path
    )
    payload = {
        "enabled": True,
        "auto_sync_sheet": bool(auto_sync_sheet),
        "sheet_id": sid,
        "sheet_url": sheet_url_from_id(sid),
        "jsonl_ledger": DEFAULT_LEDGER_REL.as_posix(),
        "updated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return {"config_path": str(target_path), **payload}


def unlink_sheet(
    *,
    repo_root: Path,
    scope: str = "global",
    global_config_path: Path | None = None,
) -> dict[str, Any]:
    """Remove the linked Google Sheet config for the selected scope."""
    target_path = config_path_for_scope(
        repo_root=repo_root, scope=scope, global_config_path=global_config_path
    )
    existed = target_path.is_file()
    if existed:
        target_path.unlink()
    return {"config_path": str(target_path), "removed": existed}


def build_bootstrap_batch_ops() -> list[dict[str, Any]]:
    """Return initial header and live KPI formula layout for bootstrapping a blank Sheet."""
    return [
        {
            "op": "write",
            "range": f"{DASHBOARD_TAB}!A1:I2",
            "data": [
                ["TRIP SITTER -- TWO-KEY AUDIT TELEMETRY & RUN LEDGER", "", "", "", "", "", "", "Status", "ACTIVE"],
                [
                    "User-Linked Audit Telemetry Dashboard (Cloud + Local + CI)",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "",
                    "Last Run UTC",
                    f'=IFERROR(INDEX({RUNS_TAB}!B2:B, COUNTA({RUNS_TAB}!A2:A)), "NONE")',
                ],
            ],
        },
        {
            "op": "write",
            "range": f"{DASHBOARD_TAB}!A4:E13",
            "data": [
                ["Audit KPI", "Live Value", "Formula Source", "Target", "Notes"],
                ["Total Audit Runs", f"=COUNTA({RUNS_TAB}!A2:A)", RUNS_TAB, ">= 1", "All /trip-check runs logged"],
                ["GO Runs", f'=COUNTIF({RUNS_TAB}!H2:H, "*GO*")-COUNTIF({RUNS_TAB}!H2:H, "*NO-GO*")', RUNS_TAB, "100% pre-merge", "Runs passing Two-Key GO"],
                ["NO-GO Runs", f'=COUNTIF({RUNS_TAB}!H2:H, "*NO-GO*")', RUNS_TAB, "0 at release", "Blocked until remediated"],
                ["Overall Pass Rate", "=IFERROR(B6/B5, 0)", "Calculated", ">= 90%", "Share of runs passing GO"],
                ["Total Blockers Caught", f"=SUM({RUNS_TAB}!K2:K)", RUNS_TAB, "Tracked", "Deduplicated BLOCKER findings"],
                ["Total Majors Caught", f"=SUM({RUNS_TAB}!L2:L)", RUNS_TAB, "Tracked", "Deduplicated MAJOR findings"],
                ["Total Nits Caught", f"=SUM({RUNS_TAB}!M2:M)", RUNS_TAB, "Tracked", "Deduplicated NIT findings"],
                ["Unique Documents Audited", f'=IFERROR(COUNTA(UNIQUE(FILTER({RUNS_TAB}!E2:E, {RUNS_TAB}!E2:E<>""))), 0)', RUNS_TAB, "Expand", "Distinct docs verified"],
                ["Latest Final Verdict", f'=IFERROR(INDEX({RUNS_TAB}!H2:H, COUNTA({RUNS_TAB}!A2:A)), "NONE")', RUNS_TAB, "GO", "Most recent verdict"],
            ],
        },
        {
            "op": "write",
            "range": f"{RUNS_TAB}!A1:P1",
            "data": [[
                "Run_ID", "Timestamp_UTC", "Environment", "Repo", "Target_Doc",
                "Doc_SHA256", "Git_Commit", "Final_Verdict", "Key1_Status",
                "Channels_Reported", "Blockers", "Majors", "Nits",
                "Summary_Notes", "PR_or_Issue", "Report_Path",
            ]],
        },
        {
            "op": "write",
            "range": f"{CHANNELS_TAB}!A1:I1",
            "data": [[
                "Run_ID", "Timestamp_UTC", "Target_Doc", "Channel", "Status",
                "Blockers", "Majors", "Nits", "Key_Finding",
            ]],
        },
    ]


def bootstrap_sheet_tabs(
    sheet_id: str,
    *,
    gsheets_bin: str = "gsheets",
) -> dict[str, Any]:
    """Ensure the 3 Trip Sitter tabs and KPI headers exist on a user-linked Google Sheet."""
    info_proc = subprocess.run(
        [gsheets_bin, "readonly", "list-sheets", sheet_id, "--json"],
        text=True,
        capture_output=True,
        check=False,
    )
    if info_proc.returncode != 0:
        raise RuntimeError(
            f"Unable to read sheets on {sheet_id}: {info_proc.stderr.strip() or info_proc.stdout.strip()}"
        )
    sheets = json.loads(info_proc.stdout)
    existing_titles = {str(s["title"]) for s in sheets}
    created_tabs: list[str] = []

    if DASHBOARD_TAB not in existing_titles:
        if len(sheets) == 1 and str(sheets[0]["title"]) in ("Sheet1", "Sheet 1"):
            subprocess.run(
                [gsheets_bin, "mutate", "rename-sheet", sheet_id, "--sheet-id", str(sheets[0]["id"]), "--title", DASHBOARD_TAB],
                check=True,
                text=True,
                capture_output=True,
            )
        else:
            subprocess.run(
                [gsheets_bin, "mutate", "add-sheet", sheet_id, "--title", DASHBOARD_TAB],
                check=True,
                text=True,
                capture_output=True,
            )
        created_tabs.append(DASHBOARD_TAB)

    for tab_name in (RUNS_TAB, CHANNELS_TAB):
        if tab_name not in existing_titles:
            subprocess.run(
                [gsheets_bin, "mutate", "add-sheet", sheet_id, "--title", tab_name],
                check=True,
                text=True,
                capture_output=True,
            )
            created_tabs.append(tab_name)

    if created_tabs:
        ops = build_bootstrap_batch_ops()
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", encoding="utf-8", delete=False) as tmp:
            json.dump(ops, tmp, indent=2)
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [gsheets_bin, "mutate", "batch", sheet_id, "-f", str(tmp_path)],
                text=True,
                capture_output=True,
                check=False,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"Bootstrap batch failed: {proc.stderr.strip() or proc.stdout.strip()}")
        finally:
            tmp_path.unlink(missing_ok=True)

    return {"sheet_id": sheet_id, "created_tabs": created_tabs}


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
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()
    except OSError:
        pass
    return "unknown"


def load_runs(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.is_file():
        return []
    runs: list[dict[str, Any]] = []
    for raw_line in ledger_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        runs.append(json.loads(line))
    return runs


def next_run_id(existing_runs: list[dict[str, Any]], now_utc: datetime) -> str:
    day_prefix = f"TS-{now_utc.strftime('%Y%m%d')}-"
    seq = 1
    for item in existing_runs:
        rid = str(item.get("run_id", ""))
        if rid.startswith(day_prefix):
            tail = rid[len(day_prefix) :]
            if tail.isdigit():
                seq = max(seq, int(tail) + 1)
    return f"{day_prefix}{seq:03d}"


def build_sheet_batch_ops(record: dict[str, Any]) -> list[dict[str, Any]]:
    run_row = [
        record["run_id"],
        record["timestamp_utc"],
        record["environment"],
        record["repo"],
        record["target_doc"],
        record["doc_sha256"],
        record["git_commit"],
        record["final_verdict"],
        record["key1_status"],
        record["channels_reported"],
        int(record["blockers"]),
        int(record["majors"]),
        int(record["nits"]),
        record["summary_notes"],
        record["pr_or_issue"],
        record["report_path"],
    ]
    ops: list[dict[str, Any]] = [
        {"op": "append", "range": f"{RUNS_TAB}!A1", "data": [run_row]}
    ]
    channels = record.get("channels") or []
    if channels:
        ch_rows = [
            [
                record["run_id"],
                record["timestamp_utc"],
                record["target_doc"],
                str(ch.get("channel", "")),
                str(ch.get("status", "")),
                int(ch.get("blockers", 0)),
                int(ch.get("majors", 0)),
                int(ch.get("nits", 0)),
                str(ch.get("key_finding", "")),
            ]
            for ch in channels
        ]
        ops.append(
            {"op": "append", "range": f"{CHANNELS_TAB}!A1", "data": ch_rows}
        )
    return ops


def sync_record_to_google_sheet(
    record: dict[str, Any],
    *,
    sheet_id: str,
    gsheets_bin: str = "gsheets",
) -> subprocess.CompletedProcess[str]:
    ops = build_sheet_batch_ops(record)
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", encoding="utf-8", delete=False
    ) as tmp:
        json.dump(ops, tmp, indent=2)
        tmp_path = Path(tmp.name)
    try:
        return subprocess.run(
            [gsheets_bin, "mutate", "batch", sheet_id, "-f", str(tmp_path)],
            text=True,
            capture_output=True,
            check=False,
        )
    finally:
        tmp_path.unlink(missing_ok=True)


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
    environment: str = "cloud",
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
    gsheets_bin: str = "gsheets",
) -> dict[str, Any]:
    if final_verdict not in VALID_VERDICTS:
        raise ValueError(
            f"Invalid final_verdict '{final_verdict}'; expected one of {VALID_VERDICTS}"
        )
    if key1_status not in VALID_STATUSES:
        raise ValueError(
            f"Invalid key1_status '{key1_status}'; expected one of {VALID_STATUSES}"
        )

    now_utc = datetime.now(timezone.utc)
    ts_str = timestamp_utc or now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    existing = load_runs(ledger_path)
    rid = run_id or next_run_id(existing, now_utc)

    resolved_target = (repo_root / target_doc).resolve()
    sha = doc_sha256 or compute_sha256(resolved_target)
    commit_sha = git_commit or current_git_short_sha(repo_root)

    report_rel = (
        ledger_path.relative_to(repo_root).as_posix()
        if ledger_path.is_relative_to(repo_root)
        else str(ledger_path)
    )
    if report_markdown is not None:
        safe_stem = Path(target_doc).stem
        reports_dir = repo_root / DEFAULT_REPORTS_REL
        reports_dir.mkdir(parents=True, exist_ok=True)
        report_file = reports_dir / f"{now_utc.strftime('%Y-%m-%d')}_{rid}_{safe_stem}.md"
        report_file.write_text(report_markdown, encoding="utf-8")
        report_rel = report_file.relative_to(repo_root).as_posix()

    record: dict[str, Any] = {
        "run_id": rid,
        "timestamp_utc": ts_str,
        "environment": environment,
        "repo": repo_name or repo_root.name,
        "target_doc": target_doc,
        "doc_sha256": sha,
        "git_commit": commit_sha,
        "final_verdict": final_verdict,
        "key1_status": key1_status,
        "channels_reported": channels_reported,
        "blockers": int(blockers),
        "majors": int(majors),
        "nits": int(nits),
        "summary_notes": summary_notes,
        "pr_or_issue": pr_or_issue,
        "report_path": report_rel,
        "channels": channels or [],
    }

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with ledger_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=False) + "\n")

    if sync_sheet and sheet_id:
        proc = sync_record_to_google_sheet(
            record, sheet_id=sheet_id, gsheets_bin=gsheets_bin
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Failed to append run {rid} to Google Sheet {sheet_id}: {proc.stderr.strip() or proc.stdout.strip()}"
            )

    return record


def format_summary(runs: list[dict[str, Any]], sheet_id: str) -> str:
    total = len(runs)
    go_count = sum(
        1 for r in runs if "GO" in str(r.get("final_verdict", "")) and "NO-GO" not in str(r.get("final_verdict", ""))
    )
    nogo_count = sum(1 for r in runs if "NO-GO" in str(r.get("final_verdict", "")))
    pass_rate = (go_count / total * 100.0) if total else 0.0
    total_blockers = sum(int(r.get("blockers", 0)) for r in runs)
    total_majors = sum(int(r.get("majors", 0)) for r in runs)
    total_nits = sum(int(r.get("nits", 0)) for r in runs)

    latest_by_doc: dict[str, dict[str, Any]] = {}
    for r in runs:
        latest_by_doc[str(r.get("target_doc", ""))] = r

    sheet_line = sheet_url_from_id(sheet_id) if sheet_id else "(unlinked -- run --link-sheet <URL> to enable)"
    lines = [
        "=== Trip Sitter Audit Telemetry Summary ===",
        f"Linked Sheet      : {sheet_line}",
        f"Total Runs        : {total} (GO: {go_count} | NO-GO: {nogo_count} | Pass Rate: {pass_rate:.1f}%)",
        f"Findings Caught   : Blockers={total_blockers} | Majors={total_majors} | Nits={total_nits}",
        "",
        "Latest Status by Document:",
    ]
    if not latest_by_doc:
        lines.append("  (no runs recorded yet)")
    else:
        for doc, rec in sorted(latest_by_doc.items()):
            lines.append(
                f"  - {doc}: {rec.get('final_verdict')} "
                f"(run={rec.get('run_id')}, sha={str(rec.get('doc_sha256', ''))[:12]}, "
                f"B/M/N={rec.get('blockers')}/{rec.get('majors')}/{rec.get('nits')}, "
                f"at={rec.get('timestamp_utc')})"
            )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Configure an optional user-linked Google Sheet and log/summarize Trip Sitter runs."
    )
    parser.add_argument("--repo-root", type=Path, default=DEFAULT_REPO_ROOT, help="Working repository root directory.")
    parser.add_argument("--ledger", type=Path, default=None, help="Override path to JSONL run ledger.")
    parser.add_argument(
        "--sheet",
        "--sheet-id",
        dest="sheet",
        default="",
        help="Optional Google Sheets URL or raw Spreadsheet ID (overrides config and TRIP_SITTER_SHEET_ID).",
    )
    parser.add_argument("--scope", choices=("repo", "global"), default="global", help="Config scope for --link-sheet / --unlink-sheet.")
    parser.add_argument("--link-sheet", default="", help="Link any Google Sheets URL or Spreadsheet ID for audit run logging.")
    parser.add_argument("--bootstrap-tabs", action="store_true", help="Create Dashboard/Runs/Channels tabs and KPI formulas on a linked Sheet.")
    parser.add_argument("--unlink-sheet", action="store_true", help="Remove the linked Google Sheet config for the selected scope.")
    parser.add_argument("--show-config", action="store_true", help="Print resolved telemetry configuration as JSON.")
    parser.add_argument("--summary", action="store_true", help="Print aggregate run counts, pass rate, and latest verdict per document.")
    parser.add_argument("--append-run", action="store_true", help="Append a completed Trip Sitter audit run record.")
    parser.add_argument("--target", default="", help="Relative path to audited target document.")
    parser.add_argument("--verdict", default="", choices=("", *VALID_VERDICTS), help="Final Two-Key verdict.")
    parser.add_argument("--key1-status", default="GO", choices=VALID_STATUSES, help="Key 1 deterministic status.")
    parser.add_argument("--channels-reported", default="5/5 (0 NOT_RUN)", help="Key 2 channel completion summary.")
    parser.add_argument("--blockers", type=int, default=0, help="Deduplicated BLOCKER count.")
    parser.add_argument("--majors", type=int, default=0, help="Deduplicated MAJOR count.")
    parser.add_argument("--nits", type=int, default=0, help="Deduplicated NIT count.")
    parser.add_argument("--environment", default="cloud", help="Execution environment tag (cloud/local/ci).")
    parser.add_argument("--repo-name", default="", help="Optional repository owner/name.")
    parser.add_argument("--doc-sha256", default=None, help="Optional explicit document SHA-256.")
    parser.add_argument("--git-commit", default=None, help="Optional explicit short Git commit SHA.")
    parser.add_argument("--summary-notes", default="", help="One-line audit summary.")
    parser.add_argument("--pr-or-issue", default="", help="Associated PR or issue reference.")
    parser.add_argument("--channels-json", type=Path, default=None, help="Optional JSON array of per-channel results.")
    parser.add_argument("--report-file", type=Path, default=None, help="Optional Markdown report file to archive.")
    parser.add_argument("--sync-sheet", action="store_true", help="Sync appended run to the linked Google Sheet (no-op if unlinked).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    repo_root = args.repo_root.resolve()

    if args.link_sheet:
        saved = link_sheet(url_or_id=args.link_sheet, repo_root=repo_root, scope=args.scope)
        print(f"[LINKED] scope={args.scope} | sheet={saved['sheet_url']} | config={saved['config_path']}")
        if args.bootstrap_tabs:
            boot = bootstrap_sheet_tabs(saved["sheet_id"])
            print(f"[BOOTSTRAPPED] sheet_id={boot['sheet_id']} | created_tabs={boot['created_tabs']}")
        return 0

    if args.unlink_sheet:
        res = unlink_sheet(repo_root=repo_root, scope=args.scope)
        print(f"[UNLINKED] scope={args.scope} | removed={res['removed']} | config={res['config_path']}")
        return 0

    cfg = resolve_telemetry_config(repo_root=repo_root, cli_sheet=args.sheet or None)
    ledger_path = args.ledger.resolve() if args.ledger else Path(cfg["jsonl_ledger"])

    if args.show_config:
        print(json.dumps(cfg, indent=2))
        return 0

    if args.append_run:
        if not args.target or not args.verdict:
            parser.error("--append-run requires both --target and --verdict")
        channels_data = (
            json.loads(args.channels_json.read_text(encoding="utf-8"))
            if args.channels_json
            else []
        )
        report_md = (
            args.report_file.read_text(encoding="utf-8")
            if args.report_file
            else None
        )
        do_sync = bool((args.sync_sheet or cfg["auto_sync_sheet"]) and cfg["enabled"] and cfg["sheet_id"])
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
        )
        sync_tag = f"sheet={cfg['sheet_id'][:10]}..." if do_sync else "sheet=unlinked"
        print(
            f"[LOGGED] {record['run_id']} | {record['target_doc']} | "
            f"{record['final_verdict']} | B/M/N={record['blockers']}/{record['majors']}/{record['nits']} | {sync_tag}"
        )

    if args.summary or not args.append_run:
        runs = load_runs(ledger_path)
        print(format_summary(runs, sheet_id=cfg["sheet_id"]))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
