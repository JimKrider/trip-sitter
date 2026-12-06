"""Unit tests for Trip Sitter Key 1 deterministic grounding checks and SHA-256 ledger."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import grounding_check as gc  # noqa: E402


def _scaffold_minimal_plugin(root: Path) -> None:
    (root / "assets").mkdir(parents=True, exist_ok=True)
    (root / "assets" / "logo.svg").write_text("<svg></svg>", encoding="utf-8")
    (root / ".agents").mkdir(parents=True, exist_ok=True)
    (root / ".agents" / "skills.json").write_text(
        json.dumps({"entries": [{"path": "skills"}]}), encoding="utf-8"
    )
    (root / ".agents" / "agents.json").write_text(
        json.dumps({"entries": [{"path": "agents"}]}), encoding="utf-8"
    )
    (root / "plugin.json").write_text(
        json.dumps(
            {
                "name": "sample-plugin",
                "displayName": "Sample Plugin",
                "version": "0.1.0",
                "description": "Minimal valid test plugin.",
                "logo": "assets/logo.svg",
                "license": "Apache-2.0",
            }
        ),
        encoding="utf-8",
    )
    skill_dir = root / "skills" / "demo-skill"
    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: Demo skill.\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    agents_dir = root / "agents"
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / "demo-agent.md").write_text(
        "---\nname: demo-agent\ndescription: Demo agent.\n---\n\n# Agent\n",
        encoding="utf-8",
    )


class TestGroundingCheck(unittest.TestCase):
    def test_live_repository_passes_strict(self) -> None:
        result = gc.validate_strict(REPO_ROOT)
        self.assertTrue(result["ok"], f"Live repo failed strict check: {result['errors']}")
        self.assertEqual(len(result["stats"]["skills"]), 7)
        self.assertEqual(result["stats"]["agent_count"], 8)

    def test_oversized_skill_fails_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            bloated = "---\nname: demo-skill\ndescription: Bloated.\n---\n\n" + ("x" * 9000)
            (root / "skills" / "demo-skill" / "SKILL.md").write_text(bloated, encoding="utf-8")
            result = gc.validate_strict(root)
            self.assertFalse(result["ok"])
            self.assertTrue(any("exceeds 8192 B cap" in err for err in result["errors"]))

    def test_broken_relative_link_fails_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            (root / "README.md").write_text(
                "# Demo\n\nSee [Missing](docs/does_not_exist.md).\n", encoding="utf-8"
            )
            result = gc.validate_strict(root)
            self.assertFalse(result["ok"])
            self.assertTrue(any("Broken relative link" in err for err in result["errors"]))

    def test_hardcoded_home_path_and_link_escape_fail_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            outer = Path(tmp)
            (outer / "outside.md").write_text("# Outside\n", encoding="utf-8")
            root = outer / "plugin"
            _scaffold_minimal_plugin(root)
            (root / "README.md").write_text(
                "# Demo\n\nPath: /Users/alice/secret/file.py and /home/bob/work/app.py\n"
                "Escape: [Out](../outside.md)\n",
                encoding="utf-8",
            )
            result = gc.validate_strict(root)
            self.assertFalse(result["ok"])
            self.assertTrue(any("Hardcoded workstation home path" in err for err in result["errors"]))
            self.assertTrue(any("Broken relative link" in err for err in result["errors"]))

    def test_audit_doc_catches_stub_dual_packed_and_missing_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            bad_doc = root / "spec.md"
            bad_doc.write_text(
                "# Spec\n\n"
                "Owner: TBD\n\n"
                "Script: `scripts/nonexistent_pipeline.py`\n\n"
                "| Metric | Value |\n"
                "| :--- | :--- |\n"
                "| Ratio | $102.59 / 0.68x |\n",
                encoding="utf-8",
            )
            result = gc.audit_document(bad_doc, root)
            self.assertFalse(result["ok"])
            joined = "\n".join(result["findings"])
            self.assertIn("STUB", joined)
            self.assertIn("DUAL_PACKED_CELL", joined)
            self.assertIn("MISSING_PATH", joined)

    def test_audit_doc_clean_passes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            clean_doc = root / "clean.md"
            clean_doc.write_text(
                "# Clean Spec\n\n"
                "Verified manifest: `plugin.json` and `skills/demo-skill/SKILL.md`.\n\n"
                "| Driver | Reading | Meaning |\n"
                "| :--- | :---: | :--- |\n"
                "| Ratio | 0.68x | Single standalone number per cell. |\n",
                encoding="utf-8",
            )
            result = gc.audit_document(clean_doc, root)
            self.assertTrue(result["ok"], f"Expected clean pass, got: {result['findings']}")

    def test_audit_doc_ignore_glob_and_tripsitterignore(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            spec = root / "runtime_spec.md"
            spec.write_text(
                "# Runtime Spec\n\n"
                "Cursor file: `workspace/staging/drive_changes_cursor.json`\n"
                "Missing script: `scripts/missing_real_script.py`\n",
                encoding="utf-8",
            )
            # Without ignores, both paths fail
            r_raw = gc.audit_document(spec, root)
            self.assertFalse(r_raw["ok"])
            self.assertEqual(len(r_raw["findings"]), 2)

            # With CLI --ignore-glob, runtime cursor passes while real missing script still fails
            r_cli = gc.audit_document(spec, root, ignore_globs=["workspace/staging/*"])
            self.assertFalse(r_cli["ok"])
            self.assertEqual(len(r_cli["findings"]), 1)
            self.assertIn("scripts/missing_real_script.py", r_cli["findings"][0])

            # With .tripsitterignore at repo root covering both, doc passes cleanly
            (root / ".tripsitterignore").write_text(
                "# Runtime-only files\nworkspace/staging/*\nscripts/missing_real_script.py\n",
                encoding="utf-8",
            )
            r_file = gc.audit_document(spec, root)
            self.assertTrue(r_file["ok"], f"Expected clean pass with .tripsitterignore: {r_file['findings']}")

    def test_planted_eval_fixture_achieves_full_key1_recall(self) -> None:
        eval_meta = json.loads(
            (REPO_ROOT / "evals" / "planted_hallucinations.json").read_text(encoding="utf-8")
        )
        fixture_path = REPO_ROOT / eval_meta["fixture"]
        result = gc.audit_document(fixture_path, REPO_ROOT)
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], eval_meta["expected_key1_status"])
        joined = "\n".join(result["findings"])
        for defect in eval_meta["planted_defects"]:
            if defect["detector"] == "KEY_1":
                self.assertIn(
                    defect["category"],
                    joined,
                    f"Key 1 missed planted defect {defect['id']} ({defect['category']})",
                )
                if defect.get("match_token"):
                    self.assertIn(
                        defect["match_token"],
                        joined,
                        f"Key 1 missed match_token for {defect['id']} ({defect['match_token']})",
                    )

    def test_ledger_seal_verify_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            spec = root / "spec.md"
            spec.write_text("# Spec v1\n", encoding="utf-8")
            ledger = root / "GROUNDING_LEDGER.md"

            b1 = gc.seal_block(ledger, spec, "Resolved unit-scale break in Section 2.", root)
            self.assertTrue(b1["ok"])
            self.assertEqual(b1["prev_hash"], "GENESIS")

            spec.write_text("# Spec v2\n", encoding="utf-8")
            b2 = gc.seal_block(ledger, spec, "Verified all repo paths via PROOF.", root)
            self.assertTrue(b2["ok"])
            self.assertEqual(b2["prev_hash"], b1["block_hash"])

            v_ok = gc.verify_ledger(ledger)
            self.assertTrue(v_ok["ok"], f"Ledger verification failed: {v_ok['errors']}")
            self.assertEqual(v_ok["block_count"], 2)

            # Tamper with Block #001 summary and verify detection
            tampered = ledger.read_text(encoding="utf-8").replace(
                "Resolved unit-scale break in Section 2.",
                "Quietly edited historical record.",
            )
            ledger.write_text(tampered, encoding="utf-8")
            v_bad = gc.verify_ledger(ledger)
            self.assertFalse(v_bad["ok"])
            self.assertTrue(any("TAMPER DETECTED" in err for err in v_bad["errors"]))

    def test_abort_on_key1_fail_short_circuits_all_key2_channels(self) -> None:
        fixture_path = REPO_ROOT / "examples" / "flawed_system_spec.md"
        audit = gc.audit_document(fixture_path, REPO_ROOT)
        self.assertFalse(audit["ok"])
        plan = gc.plan_channels_and_slices(
            fixture_path,
            REPO_ROOT,
            key1_ok=audit["ok"],
            abort_on_key1_fail=True,
        )
        self.assertTrue(plan["aborted_on_key1_fail"])
        self.assertEqual(plan["key2_gate_status"], "SKIPPED_KEY1_FAIL")
        self.assertEqual(plan["required_channels"], [])
        self.assertEqual(plan["skipped_channels"], list(gc.ALL_KEY2_CHANNELS))
        for ch in gc.ALL_KEY2_CHANNELS:
            self.assertEqual(plan["decisions"][ch]["status"], "SKIPPED_KEY1_FAIL")

    def test_deterministic_router_skips_irrelevant_channels_and_emits_scoped_slices(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            prose_doc = root / "glossary_notes.md"
            prose_doc.write_text(
                "# Product Glossary\n\n"
                "## Overview\n\n"
                "This narrative guide defines plain-English product terminology for readers.\n",
                encoding="utf-8",
            )
            prose_plan = gc.plan_channels_and_slices(
                prose_doc,
                root,
                key1_ok=True,
            )
            self.assertEqual(prose_plan["required_channels"], ["DOCS"])
            for skipped in ("QUANT", "PROOF", "OPS", "SYNC"):
                self.assertEqual(prose_plan["decisions"][skipped]["status"], "SKIPPED_ROUTER")
            self.assertEqual(prose_plan["decisions"]["DOCS"]["tier"], "fast")
            self.assertEqual(prose_plan["decisions"]["DOCS"]["antigravity_model"], "flash")
            self.assertEqual(prose_plan["decisions"]["DOCS"]["claude_model"], "haiku")

            # Multi-section spec where QUANT only needs the numeric section, not pure prose/infra sections
            mixed_doc = root / "mixed_spec.md"
            mixed_doc.write_text(
                "# Service Spec\n\n"
                "## Narrative Context\n\n"
                + ("Plain qualitative background sentence without numbers or commands. " * 18)
                + "\n\n## Latency Budget\n\n"
                "| Stage | Budget |\n"
                "| :--- | :---: |\n"
                "| Parse | 25ms |\n\n"
                "## Operational Rollback\n\n"
                "If deployment fails, trigger immediate rollback and revoke OAuth token.\n",
                encoding="utf-8",
            )
            slices_dir = root / ".tripsitter" / "slices"
            mixed_plan = gc.plan_channels_and_slices(
                mixed_doc,
                root,
                key1_ok=True,
                emit_slices_dir=slices_dir,
            )
            self.assertIn("QUANT", mixed_plan["required_channels"])
            self.assertIn("OPS", mixed_plan["required_channels"])
            self.assertIn("DOCS", mixed_plan["required_channels"])
            self.assertNotIn("SYNC", mixed_plan["required_channels"])
            quant_slice = (slices_dir / "slice__quant.md").read_text(encoding="utf-8")
            self.assertIn("## Latency Budget", quant_slice)
            self.assertNotIn("## Narrative Context", quant_slice)
            self.assertNotIn("## Operational Rollback", quant_slice)
            self.assertLess(
                mixed_plan["slices"]["QUANT"]["slice_bytes"],
                mixed_plan["slices"]["QUANT"]["full_doc_bytes"],
            )

    def test_incremental_recheck_skips_clean_cached_channels_until_section_changes(self) -> None:
        import telemetry_ledger as tl  # noqa: PLC0415

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            (root / "scripts").mkdir(parents=True, exist_ok=True)
            (root / "scripts" / "billing.py").write_text("# billing\n", encoding="utf-8")
            spec = root / "spec.md"
            spec.write_text(
                "# Billing Spec\n\n"
                "## Pricing Math\n\n"
                "| Tier | Price |\n"
                "| :--- | :---: |\n"
                "| Pro | $49 |\n\n"
                "## File Layout\n\n"
                "Verified handler path: `scripts/billing.py` and flag `--dry-run`.\n\n"
                "## Deployment & Rollback\n\n"
                "On webhook auth failure, trigger immediate rollback.\n",
                encoding="utf-8",
            )
            runs_ledger = root / ".tripsitter" / "runs.jsonl"
            tl.append_run(
                repo_root=root,
                ledger_path=runs_ledger,
                target_doc="spec.md",
                final_verdict="HALLUCINATING -- NO-GO",
                key1_status="GO",
                blockers=1,
                majors=0,
                nits=0,
                channels_reported="4/5 Required (0 NOT_RUN)",
                channels=[
                    {"channel": "KEY 1", "status": "GO", "blockers": 0, "majors": 0, "nits": 0},
                    {"channel": "QUANT", "status": "GO", "blockers": 0, "majors": 0, "nits": 0},
                    {"channel": "PROOF", "status": "NO-GO", "blockers": 1, "majors": 0, "nits": 0},
                    {"channel": "DOCS", "status": "GO", "blockers": 0, "majors": 0, "nits": 0},
                    {"channel": "OPS", "status": "GO", "blockers": 0, "majors": 0, "nits": 0},
                    {"channel": "SYNC", "status": "SKIPPED_ROUTER", "blockers": 0, "majors": 0, "nits": 0},
                ],
                sync_sheet=False,
            )

            # Pass 2 with unchanged sections: ONLY PROOF needs to re-run!
            pass2 = gc.plan_channels_and_slices(
                spec,
                root,
                key1_ok=True,
                failed_only=True,
                runs_ledger_path=runs_ledger,
            )
            self.assertEqual(pass2["required_channels"], ["PROOF"])
            self.assertEqual(pass2["decisions"]["QUANT"]["status"], "SKIPPED_CLEAN_CACHE")
            self.assertEqual(pass2["decisions"]["DOCS"]["status"], "SKIPPED_CLEAN_CACHE")
            self.assertEqual(pass2["decisions"]["OPS"]["status"], "SKIPPED_CLEAN_CACHE")
            self.assertEqual(pass2["decisions"]["SYNC"]["status"], "SKIPPED_ROUTER")

            # Now edit Pricing Math section: QUANT + DOCS become dirty alongside PROOF, while OPS stays cached!
            spec.write_text(
                spec.read_text(encoding="utf-8").replace("| Pro | $49 |", "| Pro | $59 |"),
                encoding="utf-8",
            )
            pass2_dirty = gc.plan_channels_and_slices(
                spec,
                root,
                key1_ok=True,
                failed_only=True,
                runs_ledger_path=runs_ledger,
            )
            self.assertEqual(pass2_dirty["required_channels"], ["QUANT", "PROOF", "DOCS"])
            self.assertEqual(pass2_dirty["decisions"]["OPS"]["status"], "SKIPPED_CLEAN_CACHE")
            self.assertIn("Pricing Math", pass2_dirty["dirty_sections"])

    def test_agent_model_tiers_match_manifest(self) -> None:
        agents_cfg = json.loads((REPO_ROOT / ".agents" / "agents.json").read_text(encoding="utf-8"))
        tiers = agents_cfg["modelTiers"]
        self.assertEqual(tiers["trip-docs"]["tier"], "fast")
        self.assertEqual(tiers["trip-sync"]["tier"], "fast")
        self.assertEqual(tiers["trip-quant"]["tier"], "reasoning")
        self.assertEqual(tiers["trip-proof"]["tier"], "reasoning")
        self.assertEqual(tiers["trip-ops"]["tier"], "reasoning")

    def test_unquoted_colon_in_yaml_frontmatter_fails_strict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            (root / "skills" / "demo-skill" / "SKILL.md").write_text(
                "---\nname: demo-skill\ndescription: Audit channels: QUANT, PROOF\n---\n\n# Demo\n",
                encoding="utf-8",
            )
            bad = gc.validate_strict(root)
            self.assertFalse(bad["ok"])
            self.assertTrue(any("unquoted YAML frontmatter value" in err for err in bad["errors"]))

            (root / "skills" / "demo-skill" / "SKILL.md").write_text(
                '---\nname: demo-skill\ndescription: "Audit channels: QUANT, PROOF"\n---\n\n# Demo\n',
                encoding="utf-8",
            )
            good = gc.validate_strict(root)
            self.assertTrue(good["ok"], f"Expected quoted YAML value to pass: {good['errors']}")

    def test_ast_cli_flag_and_symbol_verification(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            (root / "scripts").mkdir(parents=True, exist_ok=True)
            (root / "scripts" / "worker.py").write_text(
                "import argparse\n\n"
                "BATCH_LIMIT = 500\n\n"
                "def reconcile_invoices(dry_run: bool = False) -> int:\n"
                "    return 0\n\n"
                "def main() -> None:\n"
                "    p = argparse.ArgumentParser()\n"
                "    p.add_argument('--dry-run', action='store_true')\n"
                "    p.add_argument('--batch-size', type=int, default=BATCH_LIMIT)\n"
                "    p.parse_args()\n",
                encoding="utf-8",
            )
            bad_spec = root / "bad_cli.md"
            bad_spec.write_text(
                "# Worker Spec\n\n"
                "Invoke `python3 scripts/worker.py --dry-run --verify-sync` and call "
                "`scripts/worker.py::missing_handler`.\n",
                encoding="utf-8",
            )
            bad_res = gc.audit_document(bad_spec, root)
            self.assertFalse(bad_res["ok"])
            joined = "\n".join(bad_res["findings"])
            self.assertIn("UNKNOWN_CLI_FLAG", joined)
            self.assertIn("--verify-sync", joined)
            self.assertIn("MISSING_SYMBOL", joined)
            self.assertIn("missing_handler", joined)

            good_spec = root / "good_cli.md"
            good_spec.write_text(
                "# Worker Spec\n\n"
                "Invoke `python3 scripts/worker.py --dry-run --batch-size 100` and call "
                "`scripts/worker.py::reconcile_invoices`.\n\n"
                "```bash\n"
                "python3 scripts/worker.py \\\n"
                "  --dry-run\n"
                "```\n",
                encoding="utf-8",
            )
            good_res = gc.audit_document(good_spec, root)
            self.assertTrue(good_res["ok"], f"Expected valid AST CLI/symbol pass, got: {good_res['findings']}")

    def test_extract_typed_nodes_and_cross_section_quant_queue(self) -> None:
        fixture_path = REPO_ROOT / "examples" / "flawed_system_spec.md"
        pack_path = REPO_ROOT / "resources" / "standards" / "packs" / "finance-crypto.md"
        nodes = gc.extract_typed_nodes(fixture_path, REPO_ROOT, standard_paths=[pack_path])
        cats = nodes["categories"]
        self.assertGreaterEqual(nodes["node_counts"]["QUANT"], 10)
        self.assertTrue(
            any("100 - (145 / 300) = 99.52%" in e["expr"] for e in cats["QUANT"]["equations_and_bounds"])
        )
        unexpanded = {a["token"] for a in cats["DOCS"]["acronyms"] if not a["expanded"]}
        self.assertIn("Q-BILL", unexpanded)
        self.assertIn("RDX-4", unexpanded)
        neg = cats["OPS"]["negative_space_flags"]
        self.assertTrue(neg["has_infra_or_deploy_surface"])
        self.assertTrue(neg["has_auth_surface"])
        self.assertFalse(neg["has_explicit_lock_primitive"])
        self.assertFalse(neg["has_actionable_rollback_signal"])

        # Verify global QUANT equation index surfaces inside slice__quant.md even across headings
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            cross_doc = root / "cross_heading.md"
            cross_doc.write_text(
                "# Pipeline Spec\n\n"
                "## Overview\n\n"
                "Global constant `BATCH_CAP = 500` governs worker flushes.\n\n"
                "## Throughput Table\n\n"
                "| Stage | Rate |\n"
                "| :--- | :---: |\n"
                "| Ingest | 50ms |\n",
                encoding="utf-8",
            )
            sdir = root / ".tripsitter" / "slices"
            gc.plan_channels_and_slices(cross_doc, root, key1_ok=True, emit_slices_dir=sdir)
            q_slice = (sdir / "slice__quant.md").read_text(encoding="utf-8")
            self.assertIn("## Key 1 Pre-Parsed `QUANT` Node Queue", q_slice)
            self.assertIn("BATCH_CAP = 500", q_slice)

    def test_extract_nodes_cli_json_and_no_abort_flag(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            sdir = Path(tmp) / "slices"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gc.main(
                    [
                        "--repo-root",
                        str(REPO_ROOT),
                        "--audit-doc",
                        "examples/flawed_system_spec.md",
                        "--extract-nodes",
                        "--plan-channels",
                        "--no-abort-on-key1-fail",
                        "--emit-slices",
                        str(sdir),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 1)
            payload = json.loads(buf.getvalue())
            self.assertIn("typed_nodes", payload)
            self.assertIn("QUANT", payload["typed_nodes"]["categories"])
            self.assertTrue((sdir / "slice__quant.md").is_file())
            self.assertTrue((sdir / "slice__ops.md").is_file())
            self.assertIn("3. Architecture & Operational Notes", (sdir / "slice__sync.md").read_text(encoding="utf-8"))

    def test_log_run_records_key1_fail_fast_and_defers_when_routing_passes(self) -> None:
        import contextlib
        import io

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _scaffold_minimal_plugin(root)
            # Explicitly disable remote sheet sync inside this temp repo so tests never hit external Sheets
            (root / ".tripsitter.json").write_text(
                json.dumps({"enabled": False, "auto_sync_sheet": False}), encoding="utf-8"
            )
            bad_doc = root / "bad.md"
            bad_doc.write_text("# Draft\n\nOwner: TBD\n", encoding="utf-8")
            runs_file = root / ".tripsitter" / "runs.jsonl"

            buf1 = io.StringIO()
            with contextlib.redirect_stdout(buf1):
                rc1 = gc.main(
                    [
                        "--repo-root",
                        str(root),
                        "--audit-doc",
                        "bad.md",
                        "--abort-on-key1-fail",
                        "--plan-channels",
                        "--runs-ledger",
                        str(runs_file),
                        "--log-run",
                        "--environment",
                        "ci",
                        "--json",
                    ]
                )
            self.assertEqual(rc1, 1)
            out1 = json.loads(buf1.getvalue())
            self.assertTrue(out1["telemetry"]["logged"])
            logged_rows = [json.loads(ln) for ln in runs_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            self.assertEqual(len(logged_rows), 1)
            self.assertEqual(logged_rows[0]["final_verdict"], "HALLUCINATING -- NO-GO")
            self.assertEqual(logged_rows[0]["channels_reported"], "0/5 (SKIPPED_KEY1_FAIL)")

            clean_doc = root / "clean.md"
            clean_doc.write_text("# Clean\n\nPlain verified text.\n", encoding="utf-8")
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = gc.main(
                    [
                        "--repo-root",
                        str(root),
                        "--audit-doc",
                        "clean.md",
                        "--abort-on-key1-fail",
                        "--plan-channels",
                        "--runs-ledger",
                        str(runs_file),
                        "--log-run",
                        "--json",
                    ]
                )
            self.assertEqual(rc2, 0)
            out2 = json.loads(buf2.getvalue())
            self.assertFalse(out2["telemetry"]["logged"])
            self.assertTrue(out2["telemetry"]["deferred_to_key2"])
            self.assertEqual(len(runs_file.read_text(encoding="utf-8").splitlines()), 1)

    def test_channel_sliced_standard_and_key1_only_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "scripts").mkdir(parents=True, exist_ok=True)
            (root / "scripts" / "app.py").write_text(
                "import argparse\np = argparse.ArgumentParser()\np.add_argument('--fast')\n",
                encoding="utf-8",
            )
            std = root / "pack.md"
            std.write_text(
                "# Pack\n\n## Channel 1: QUANT\nQUANT_RULE_TOKEN\n\n## Channel 2: PROOF\nPROOF_RULE_TOKEN\n",
                encoding="utf-8",
            )
            doc = root / "spec.md"
            doc.write_text(
                "# Spec\n\n## Budget\nCost is `$10`.\n\n## CLI\nRun `python3 scripts/app.py --fast`.\n",
                encoding="utf-8",
            )
            slices_dir = root / "slices"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gc.main(
                    [
                        "--repo-root",
                        str(root),
                        "--audit-doc",
                        "spec.md",
                        "--standard",
                        "pack.md",
                        "--plan-channels",
                        "--emit-slices",
                        str(slices_dir),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 0)
            quant_slice = (slices_dir / "slice__quant.md").read_text(encoding="utf-8")
            proof_slice = (slices_dir / "slice__proof.md").read_text(encoding="utf-8")
            self.assertIn("QUANT_RULE_TOKEN", quant_slice)
            self.assertNotIn("PROOF_RULE_TOKEN", quant_slice)
            self.assertIn("PROOF_RULE_TOKEN", proof_slice)
            self.assertNotIn("QUANT_RULE_TOKEN", proof_slice)
            self.assertIn("Key 1 Verified Code Paths (skip re-check): `1`", proof_slice)
            self.assertIn("Key 1 Verified CLI Flags (skip re-check): `1`", proof_slice)

            buf_k1 = io.StringIO()
            with contextlib.redirect_stdout(buf_k1):
                rc_k1 = gc.main(
                    [
                        "--repo-root",
                        str(root),
                        "--audit-doc",
                        "spec.md",
                        "--key1-only",
                        "--json",
                    ]
                )
            self.assertEqual(rc_k1, 0)
            out_k1 = json.loads(buf_k1.getvalue())
            self.assertEqual(out_k1["routing_plan"]["key2_gate_status"], "SKIPPED_KEY1_ONLY")
            self.assertEqual(out_k1["routing_plan"]["required_channels"], [])

    def test_audit_handoff_non_destructive_and_gap_readme(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            root = tmp_path / "repo"
            root.mkdir(parents=True, exist_ok=True)
            (root / "data").mkdir(parents=True, exist_ok=True)

            backed_bytes = b"ticker,value\nDOGE,0.42\n"
            (root / "data" / "backed_up.csv").write_bytes(backed_bytes)

            cloud_bytes = b"PAR1-cloud-only-dataset"
            cloud_sha = gc.sha256_bytes(cloud_bytes)
            manifest_path = tmp_path / "backup_manifest.json"
            manifest_path.write_text(
                json.dumps(
                    {
                        "objects": [
                            {
                                "key": "layers/01/cloud_only.parquet",
                                "size_bytes": len(cloud_bytes),
                                "sha256": cloud_sha,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            chat_dir = tmp_path / "chat_brain"
            originals: dict[Path, bytes] = {
                chat_dir / "scratch" / "backed_up.csv": backed_bytes,
                chat_dir / "scratch" / "cloud_only.parquet": cloud_bytes,
                chat_dir / "scratch" / "unbacked_analysis.py": b"print('unbacked')\n",
                chat_dir / "scratch" / "raw_download.pdf": b"%PDF-1.4\nraw\n",
                chat_dir / "scratch" / ".env.production": b"API_SECRET=super-secret-value\n",
                chat_dir / ".system_generated" / "logs" / "transcript.jsonl": b'{"step":1}\n',
            }
            for fpath, content in originals.items():
                fpath.parent.mkdir(parents=True, exist_ok=True)
                fpath.write_bytes(content)

            gap_readme = chat_dir / "BACKUP_GAP_README.md"
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = gc.main(
                    [
                        "--repo-root",
                        str(root),
                        "--audit-handoff",
                        str(chat_dir),
                        "--backup-manifest",
                        str(manifest_path),
                        "--emit-gap-readme",
                        str(gap_readme),
                        "--json",
                    ]
                )
            self.assertEqual(rc, 1)
            res = json.loads(buf.getvalue())
            summary = res["summary"]
            self.assertEqual(summary["total_files"], 5)
            self.assertEqual(summary["verified_in_backup"], 2)
            self.assertEqual(summary["needs_agent_triage"], 1)
            self.assertEqual(summary["raw_intermediate_candidate"], 1)
            self.assertEqual(summary["do_not_upload_secret"], 1)

            self.assertTrue(gap_readme.is_file())
            readme_text = gap_readme.read_text(encoding="utf-8")
            self.assertIn("unbacked_analysis.py", readme_text)
            self.assertIn("raw_download.pdf", readme_text)
            self.assertIn(".env.production", readme_text)
            self.assertIn("REDACTED_SECRET", readme_text)
            self.assertNotIn("super-secret-value", readme_text)

            doc_audit = gc.audit_document(gap_readme, root)
            self.assertTrue(doc_audit["ok"], f"Generated BACKUP_GAP_README failed Key 1: {doc_audit['findings']}")

            for fpath, expected_bytes in originals.items():
                self.assertTrue(fpath.is_file(), f"Zero-wipe violation: missing {fpath}")
                self.assertEqual(fpath.read_bytes(), expected_bytes)

    def test_ts1_glossary_bidirectional_and_max_sentence_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = root / "spec.md"
            doc.write_text(
                "# Service Spec\n\n"
                "## 1. Overview\n"
                "The `XYZ` service runs `PL-1` through `PL-3` with `JSON` / `JSONL` telemetry "
                "and `Alpha Tag` rules.\n"
                "Also `OOR` appears before Distributed Order Routing (`OOR`) is expanded, "
                "and `MISS` is never defined.\n\n"
                "Here is a long sentence with `some/very/long/backtick/path/that/counts/as/one/word` "
                "plus one two three four five six seven eight nine ten eleven twelve.\n\n"
                "## 2. Acronym & Term Key\n\n"
                "| Term 1 | Def 1 | Term 2 | Def 2 |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| `XYZ` | Example service | `PL-1 .. PL-3` | Pipeline stages |\n"
                "| `JSON` / `JSONL` | Interchange formats | `Alpha Tag` | Multi-word tag |\n"
                "| `UNUSED_TAG` | Never referenced | | |\n",
                encoding="utf-8",
            )
            # Strip backticks around OOR and MISS in prose so they are tested as prose acronyms
            prose_doc = root / "spec_prose.md"
            prose_doc.write_text(
                doc.read_text(encoding="utf-8")
                .replace("Also `OOR` appears", "Also OOR appears")
                .replace("and `MISS` is never defined.", "and MISS is never defined."),
                encoding="utf-8",
            )
            res = gc.audit_document(
                prose_doc,
                root,
                check_glossary=True,
                max_sentence_words=15,
            )
            self.assertFalse(res["ok"])
            joined = "\n".join(res["findings"])
            self.assertIn("UNUSED_GLOSSARY_TERM", joined)
            self.assertIn("UNUSED_TAG", joined)
            self.assertIn("MISSING_GLOSSARY_TERM", joined)
            self.assertIn("MISS", joined)
            self.assertIn("OUT_OF_ORDER_ACRONYM", joined)
            self.assertIn("OOR", joined)
            self.assertIn("LONG_SENTENCE", joined)
            # Covered terms must not be flagged as unused
            self.assertNotIn("`XYZ`", joined)
            self.assertNotIn("`PL-1 .. PL-3`", joined)
            self.assertNotIn("`Alpha Tag`", joined)

            # Clean doc with backtick span counted as 1 word passes with max_sentence_words=18
            clean_doc = root / "clean.md"
            clean_doc.write_text(
                "# Clean Spec\n\n"
                "The `XYZ` service uses `https://example.com/a/b/c/d/e/f/g` and `JSON` output.\n\n"
                "## Glossary\n\n"
                "| Term | Definition |\n"
                "| :--- | :--- |\n"
                "| `XYZ` | Example service |\n",
                encoding="utf-8",
            )
            clean_res = gc.audit_document(
                clean_doc,
                root,
                check_glossary=True,
                max_sentence_words=18,
            )
            self.assertTrue(clean_res["ok"], f"Unexpected findings: {clean_res['findings']}")

    def test_ts2_python_ast_lexical_scope_checker(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Valid Python with future annotations, comprehensions, class/method, except
            good_py = root / "good.py"
            good_py.write_text(
                "from __future__ import annotations\n"
                "import os\n\n"
                "class Box:\n"
                "    cls_val = 10\n"
                "    def method(self, items: list[FutureType]) -> CustomRet:\n"
                "        vals = [x + 1 for x in items if x > 0]\n"
                "        try:\n"
                "            return os.path.join('a', str(len(vals)))\n"
                "        except OSError as err:\n"
                "            return str(err)\n",
                encoding="utf-8",
            )
            self.assertEqual(gc.check_python_lexical_scope(good_py), [])

            # Invalid Python: unbound name + class-body leakage into method
            bad_py = root / "bad.py"
            bad_py.write_text(
                "class Broken:\n"
                "    cls_only = 42\n"
                "    def method(self):\n"
                "        return cls_only + missing_var\n",
                encoding="utf-8",
            )
            bad_findings = gc.check_python_lexical_scope(bad_py)
            bad_names = {f["name"] for f in bad_findings}
            self.assertIn("cls_only", bad_names)
            self.assertIn("missing_var", bad_names)

            # Star import skips cleanly
            star_py = root / "star.py"
            star_py.write_text("from math import *\nx = sin(1)\n", encoding="utf-8")
            self.assertEqual(gc.check_python_lexical_scope(star_py), [])

            # --audit-doc automatically checks referenced .py files
            doc = root / "doc.md"
            doc.write_text("# Doc\n\nSee `bad.py` for details.\n", encoding="utf-8")
            audit_res = gc.audit_document(doc, root)
            self.assertFalse(audit_res["ok"])
            self.assertTrue(any("UNBOUND_PYTHON_NAME" in f for f in audit_res["findings"]))

    def test_ts3_sibling_manifest_and_unified_recheck_ledger(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / ".tripsitter_siblings.yml"
            manifest.write_text(
                "groups:\n"
                "  - name: release-docs\n"
                "    files:\n"
                "      - doc_a.md\n"
                "      - doc_b.md\n"
                "    forbidden_stale_patterns:\n"
                r'      - "v0\.1\.0"' + "\n",
                encoding="utf-8",
            )
            doc_a = root / "doc_a.md"
            doc_b = root / "doc_b.md"
            doc_a.write_text("# Doc A\n\n## 1. Overview\nCurrent version is v0.4.0.\n", encoding="utf-8")
            doc_b.write_text("# Doc B\n\nStill on v0.1.0 here.\n", encoding="utf-8")

            res = gc.audit_document(doc_a, root)
            self.assertFalse(res["ok"])
            self.assertTrue(res["has_sibling_changes"])
            self.assertTrue(any("STALE_SIBLING_CLAIM" in f for f in res["findings"]))

            # Plan with TRIP_SITTER_RUNS_JSONL and NOT_RUN channel retry
            custom_ledger = root / "custom_runs.jsonl"
            sec_hashes = gc.compute_section_hashes(doc_a.read_text(encoding="utf-8"))
            custom_ledger.write_text(
                json.dumps(
                    {
                        "run_id": "TS-TEST-001",
                        "target_doc": "doc_a.md",
                        "doc_sha256": gc.sha256_bytes(doc_a.read_bytes()),
                        "final_verdict": "HALLUCINATING -- NO-GO",
                        "section_hashes": sec_hashes,
                        "channels": [
                            {"channel": "DOCS", "status": "GO", "blockers": 0, "majors": 0},
                            {"channel": "SYNC", "status": "NOT_RUN", "blockers": 0, "majors": 0},
                        ],
                    }
                )
                + "\n",
                encoding="utf-8",
            )
            old_env = os.environ.get("TRIP_SITTER_RUNS_JSONL")
            os.environ["TRIP_SITTER_RUNS_JSONL"] = str(custom_ledger)
            try:
                plan = gc.plan_channels_and_slices(
                    doc_a,
                    root,
                    key1_ok=True,
                    failed_only=True,
                )
            finally:
                if old_env is None:
                    os.environ.pop("TRIP_SITTER_RUNS_JSONL", None)
                else:
                    os.environ["TRIP_SITTER_RUNS_JSONL"] = old_env

            self.assertEqual(plan["decisions"]["DOCS"]["status"], "SKIPPED_CLEAN_CACHE")
            self.assertEqual(plan["decisions"]["SYNC"]["status"], "REQUIRED")

    def test_ts3_sibling_manifest_scope_exempt_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / ".tripsitter_siblings.yml"
            manifest.write_text(
                "sibling_groups:\n"
                "  core_docs:\n"
                "    files:\n"
                "      - doc_a.md\n"
                "      - docs/historical_note.md\n"
                "      - doc_c.md\n"
                "forbidden_stale_patterns:\n"
                "  - pattern: \"legacy-flag\"\n"
                "    scope_exempt:\n"
                "      - docs/historical_note.md\n",
                encoding="utf-8",
            )
            (root / "docs").mkdir()
            (root / "doc_a.md").write_text("# Doc A\n\nClean.\n", encoding="utf-8")
            (root / "docs" / "historical_note.md").write_text("# Note\n\nMentions legacy-flag in history.\n", encoding="utf-8")
            (root / "doc_c.md").write_text("# Doc C\n\nClean.\n", encoding="utf-8")

            # docs/historical_note.md is scope_exempt -> zero STALE_SIBLING_CLAIM
            res_ok = gc.audit_document(root / "doc_a.md", root)
            self.assertTrue(res_ok["ok"], f"Unexpected findings: {res_ok['findings']}")
            self.assertFalse(res_ok["has_sibling_changes"])

            # Non-exempt sibling doc_c.md with legacy-flag -> triggers STALE_SIBLING_CLAIM
            (root / "doc_c.md").write_text("# Doc C\n\nStill uses legacy-flag.\n", encoding="utf-8")
            res_fail = gc.audit_document(root / "doc_a.md", root)
            self.assertFalse(res_fail["ok"])
            self.assertTrue(res_fail["has_sibling_changes"])
            self.assertTrue(any("doc_c.md" in f for f in res_fail["findings"]))
            self.assertFalse(any("historical_note.md" in f for f in res_fail["findings"]))

    def test_ts4_duplicate_gcloud_args_flag_detection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bad_doc = root / "deploy.md"
            bad_doc.write_text(
                "# Deploy\n\n"
                "```bash\n"
                "gcloud run jobs update my-job --args=\"--env,FOO=1,--env,BAR=2\"\n"
                "```\n",
                encoding="utf-8",
            )
            res = gc.audit_document(bad_doc, root)
            self.assertFalse(res["ok"])
            self.assertTrue(any("DUPLICATE_GCLOUD_ARGS_FLAG" in f for f in res["findings"]))

            good_doc = root / "deploy_ok.md"
            good_doc.write_text(
                "# Deploy\n\n"
                "```bash\n"
                "gcloud run jobs update my-job --args=\"--env=FOO=1,--env=BAR=2\"\n"
                "```\n",
                encoding="utf-8",
            )
            good_res = gc.audit_document(good_doc, root)
            self.assertTrue(good_res["ok"], f"Unexpected findings: {good_res['findings']}")

    def test_four_col_single_term_vs_dual_pair_glossary(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            single_doc = root / "single.md"
            single_doc.write_text(
                "# Single-Term Glossary Doc\n\n"
                "The Securities and Exchange Commission (`SEC`) publishes `13F` filings (`HIST-01`, `HIST-02`).\n\n"
                "## Glossary\n\n"
                "| Term or Code | Full Expansion | Domain Scope | Plain-English Operational Role |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| `SEC` | Securities and Exchange Commission | `D07` Filings | Federal securities regulator. |\n"
                "| `HIST-01, HIST-02` | Historical Backfill Streams | All Domains | Incremental archive cursors. |\n",
                encoding="utf-8",
            )
            res_single = gc.audit_document(single_doc, root, check_glossary=True)
            self.assertTrue(res_single["ok"], f"Unexpected findings on single-term 4-col glossary: {res_single['findings']}")

            dual_doc = root / "dual.md"
            dual_doc.write_text(
                "# Dual-Pair Glossary Doc\n\n"
                "Both `ALPHA` and `BETA` are referenced in body text.\n\n"
                "## Glossary\n\n"
                "| Acronym / Code | Expansion | Acronym / Code | Expansion |\n"
                "| :--- | :--- | :--- | :--- |\n"
                "| `ALPHA` | First Signal | `BETA` | Second Signal |\n",
                encoding="utf-8",
            )
            res_dual = gc.audit_document(dual_doc, root, check_glossary=True)
            self.assertTrue(res_dual["ok"], f"Unexpected findings on dual-pair 4-col glossary: {res_dual['findings']}")


if __name__ == "__main__":
    unittest.main()

