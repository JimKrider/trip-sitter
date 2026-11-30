"""Unit tests for Trip Sitter Gemini Sync Bundle generator & drift verifier."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import sync_gemini_bundle as sgb  # noqa: E402


class TestSyncGeminiBundle(unittest.TestCase):
    def test_live_gemini_sync_bundle_is_in_sync(self) -> None:
        result = sgb.verify_bundle(
            repo_root=REPO_ROOT,
            bundle_dir=REPO_ROOT / "gemini-sync",
        )
        self.assertTrue(result["ok"], f"Live gemini-sync drifted: {result['errors']}")
        self.assertEqual(result["status"], "SYNC: IN_SYNC")
        self.assertGreaterEqual(result["file_count"], 20)

    def test_drift_detected_when_source_changes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "repo"
            (root / "agents").mkdir(parents=True)
            (root / "skills" / "trip-check").mkdir(parents=True)
            (root / "resources" / "standards").mkdir(parents=True)

            (root / "GEMINI.md").write_text("# Context\nSee [agent](agents/trip-quant.md).\n", encoding="utf-8")
            (root / "agents" / "trip-quant.md").write_text("# Quant\nCheck math.\n", encoding="utf-8")
            (root / "skills" / "trip-check" / "SKILL.md").write_text(
                "# Check\nRead [spec](../../resources/standards/spec.md).\n", encoding="utf-8"
            )
            (root / "resources" / "standards" / "spec.md").write_text("# Spec\nRules.\n", encoding="utf-8")

            bundle_dir = root / "gemini-sync"
            expected, _ = sgb.build_expected_bundle(root, repo="owner/demo", branch="main")
            sgb.write_bundle(bundle_dir, expected)

            # Relative links must be rewritten to canonical GitHub URLs
            skill_text = (bundle_dir / "skill__trip-check.md").read_text(encoding="utf-8")
            self.assertIn(
                "https://github.com/owner/demo/blob/main/resources/standards/spec.md",
                skill_text,
            )
            self.assertNotIn("../../resources/standards/spec.md", skill_text)

            ok_res = sgb.verify_bundle(root, bundle_dir, repo="owner/demo", branch="main")
            self.assertTrue(ok_res["ok"])

            # Mutating canonical source without rebuilding must fail --verify
            (root / "agents" / "trip-quant.md").write_text("# Quant\nCheck math v2.\n", encoding="utf-8")
            drift_res = sgb.verify_bundle(root, bundle_dir, repo="owner/demo", branch="main")
            self.assertFalse(drift_res["ok"])
            self.assertEqual(drift_res["status"], "SYNC: OUT_OF_SYNC")
            self.assertTrue(any("agent__trip-quant.md" in e for e in drift_res["errors"]))

    def test_zip_archive_and_manifest_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zip_out = Path(tmp) / "bundle.zip"
            expected, manifest = sgb.build_expected_bundle(REPO_ROOT)
            zip_meta = sgb.build_zip(zip_out, expected)
            self.assertTrue(zip_out.is_file())
            self.assertEqual(zip_meta["entry_count"], len(expected) + 1)

            with zipfile.ZipFile(zip_out, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("gemini-sync/SYNC_MANIFEST.md", names)
                self.assertIn("gemini-sync/sync_manifest.json", names)
                self.assertIn("gemini-sync/00_TRIP_SITTER_GEM_INSTRUCTIONS.md", names)
                self.assertIn("sync_gemini_bundle.py", names)

            # Identical manifests -> IN_SYNC
            same = sgb.compare_manifests(manifest, manifest)
            self.assertTrue(same["ok"])
            self.assertEqual(same["status"], "SYNC: IN_SYNC")

            # Altered remote manifest -> OUT_OF_SYNC with exact stale file reported
            remote_mod = {
                **manifest,
                "bundle_tree_sha256": "f" * 64,
                "files": [
                    (
                        {**item, "source_sha256": "a" * 64}
                        if item["bundle_file"] == "agent__trip-quant.md"
                        else item
                    )
                    for item in manifest["files"]
                ],
            }
            diff = sgb.compare_manifests(manifest, remote_mod)
            self.assertFalse(diff["ok"])
            self.assertEqual(diff["status"], "SYNC: OUT_OF_SYNC")
            self.assertEqual(len(diff["stale_files"]), 1)
            self.assertEqual(diff["stale_files"][0]["bundle_file"], "agent__trip-quant.md")

            # check_remote must reject file:// and http:// schemes
            bad_scheme = sgb.check_remote(REPO_ROOT / "gemini-sync", remote_url="file:///etc/passwd")
            self.assertFalse(bad_scheme["ok"])
            self.assertEqual(bad_scheme["status"], "SYNC: NOT_RUN")

            # write_bundle must refuse overwriting repo_root directly
            with self.assertRaises(ValueError):
                sgb.write_bundle(Path(tmp), expected, repo_root=Path(tmp))


if __name__ == "__main__":
    unittest.main()
