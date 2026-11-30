"""Unit tests for Trip Sitter Key 1 deterministic grounding checks and SHA-256 ledger."""

from __future__ import annotations

import json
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


if __name__ == "__main__":
    unittest.main()
