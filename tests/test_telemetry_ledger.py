"""Stdlib unittest coverage for scripts/telemetry_ledger.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import telemetry_ledger as ledger  # noqa: E402


class TestTelemetryLedger(unittest.TestCase):
    def test_parse_sheet_id_from_url_and_raw_id(self) -> None:
        raw_id = "1AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
        url = f"https://docs.google.com/spreadsheets/d/{raw_id}/edit#gid=0"
        self.assertEqual(ledger.parse_sheet_id(url), raw_id)
        self.assertEqual(ledger.parse_sheet_id(raw_id), raw_id)
        self.assertEqual(ledger.parse_sheet_id(""), "")
        with self.assertRaises(ValueError):
            ledger.parse_sheet_id("invalid-sheet")

    def test_config_resolution_precedence_and_unlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            global_cfg = tmp_path / "global_config.json"
            global_id = "1GlobalSheetId0000000000000000000001"
            repo_id = "1RepoSheetId000000000000000000000002"
            env_id = "1EnvSheetId0000000000000000000000003"
            cli_id = "1CliSheetId0000000000000000000000004"

            unlinked = ledger.resolve_telemetry_config(
                repo_root=tmp_path, global_config_path=global_cfg, env={}
            )
            self.assertFalse(unlinked["enabled"])
            self.assertEqual(unlinked["sheet_id"], "")
            self.assertEqual(unlinked["source"], "unlinked")

            ledger.link_sheet(
                url_or_id=f"https://docs.google.com/spreadsheets/d/{global_id}/edit",
                repo_root=tmp_path,
                scope="global",
                global_config_path=global_cfg,
            )
            cfg_global = ledger.resolve_telemetry_config(
                repo_root=tmp_path, global_config_path=global_cfg, env={}
            )
            self.assertEqual(cfg_global["sheet_id"], global_id)
            self.assertEqual(cfg_global["source"], "global_config")

            ledger.link_sheet(
                url_or_id=f"https://docs.google.com/spreadsheets/d/{repo_id}/edit",
                repo_root=tmp_path,
                scope="repo",
                global_config_path=global_cfg,
            )
            cfg_repo = ledger.resolve_telemetry_config(
                repo_root=tmp_path, global_config_path=global_cfg, env={}
            )
            self.assertEqual(cfg_repo["sheet_id"], repo_id)
            self.assertEqual(cfg_repo["source"], "repo_config")

            cfg_env = ledger.resolve_telemetry_config(
                repo_root=tmp_path,
                global_config_path=global_cfg,
                env={"TRIP_SITTER_SHEET_ID": f"https://docs.google.com/spreadsheets/d/{env_id}/edit"},
            )
            self.assertEqual(cfg_env["sheet_id"], env_id)
            self.assertEqual(cfg_env["source"], "env:TRIP_SITTER_SHEET_ID")

            cfg_cli = ledger.resolve_telemetry_config(
                repo_root=tmp_path,
                cli_sheet=cli_id,
                global_config_path=global_cfg,
                env={"TRIP_SITTER_SHEET_ID": env_id},
            )
            self.assertEqual(cfg_cli["sheet_id"], cli_id)
            self.assertEqual(cfg_cli["source"], "cli:--sheet")

            res = ledger.unlink_sheet(
                repo_root=tmp_path, scope="repo", global_config_path=global_cfg
            )
            self.assertTrue(res["removed"])
            cfg_after = ledger.resolve_telemetry_config(
                repo_root=tmp_path, global_config_path=global_cfg, env={}
            )
            self.assertEqual(cfg_after["sheet_id"], global_id)

    def test_append_run_and_sheet_batch_sync(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            doc = tmp_path / "docs" / "spec.md"
            doc.parent.mkdir(parents=True)
            doc.write_text("# Spec\n", encoding="utf-8")
            jsonl = tmp_path / ".tripsitter" / "runs.jsonl"

            captured: list[dict] = []

            def _fake_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
                batch_file = Path(cmd[cmd.index("-f") + 1])
                captured.extend(json.loads(batch_file.read_text(encoding="utf-8")))
                return subprocess.CompletedProcess(cmd, 0, stdout="OK", stderr="")

            with mock.patch.object(subprocess, "run", side_effect=_fake_run):
                rec = ledger.append_run(
                    repo_root=tmp_path,
                    ledger_path=jsonl,
                    target_doc="docs/spec.md",
                    final_verdict="GROUNDED -- TWO-KEY GO",
                    key1_status="GO",
                    blockers=0,
                    majors=0,
                    nits=0,
                    git_commit="abc1234",
                    channels=[
                        {"channel": "KEY 1", "status": "GO", "blockers": 0, "majors": 0, "nits": 0, "key_finding": "Clean"}
                    ],
                    sync_sheet=True,
                    sheet_id="1SheetId00000000000000000000000123",
                )

            self.assertTrue(rec["run_id"].endswith("-001"))
            self.assertEqual(len(rec["doc_sha256"]), 64)
            self.assertEqual(len(captured), 2)
            self.assertEqual(captured[0]["range"], "Trip_Sitter_Runs!A1")
            self.assertEqual(captured[1]["range"], "Channel_Breakdown!A1")

            summary = ledger.format_summary(ledger.load_runs(jsonl), sheet_id="")
            self.assertIn("Total Runs        : 1 (GO: 1 | NO-GO: 0 | Pass Rate: 100.0%)", summary)
            self.assertIn("(unlinked", summary)

    def test_zero_hardcoded_sheet_ids_in_skill_or_script(self) -> None:
        skill_text = (REPO_ROOT / "skills/trip-check/SKILL.md").read_text(encoding="utf-8")
        script_text = (REPO_ROOT / "scripts/telemetry_ledger.py").read_text(encoding="utf-8")
        self.assertIsNone(ledger.SHEET_URL_ID_RE.search(skill_text))
        self.assertIsNone(ledger.SHEET_URL_ID_RE.search(script_text))


if __name__ == "__main__":
    unittest.main()
