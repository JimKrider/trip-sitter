#!/usr/bin/env python3
"""Trip Sitter Gemini Sync Bundle Generator & Drift Verifier.

Zero-dependency Python 3.9+ CLI (stdlib only) that exports Trip Sitter's
canonical Markdown assets into a flat, downloadable `gemini-sync/` folder with
embedded GitHub backlinks and SHA-256 provenance headers for Gemini Web,
Gemini Gems, NotebookLM, and Google Drive.

Modes:
  --build         Regenerate gemini-sync/ deterministically from canonical sources.
  --verify        Verify gemini-sync/ matches canonical sources byte-for-byte.
  --check-remote  Compare a local gemini-sync/sync_manifest.json against GitHub main.
  --zip PATH      Package gemini-sync/ into a downloadable zip archive.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

DEFAULT_REPO = "JimKrider/trip-sitter"
DEFAULT_BRANCH = "main"
DEFAULT_BUNDLE_DIR = "gemini-sync"

MD_LINK_RE = re.compile(r"(!?\[[^\]]*\])\(([^)]+)\)")
INLINE_CODE_SPLIT_RE = re.compile(r"(`[^`]*`)")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def collect_sources(repo_root: Path) -> list[tuple[str, str, str]]:
    """Return deterministic sorted list of (source_rel_posix, bundle_filename, category)."""
    entries: list[tuple[str, str, str]] = []

    gemini_ctx = repo_root / "GEMINI.md"
    if gemini_ctx.is_file():
        entries.append(("GEMINI.md", "01_GEMINI_CLI_CONTEXT.md", "context"))

    arch_doc = repo_root / "docs" / "ARCHITECTURE.md"
    if arch_doc.is_file():
        entries.append(("docs/ARCHITECTURE.md", "doc__ARCHITECTURE.md", "doc"))

    agents_dir = repo_root / "agents"
    if agents_dir.is_dir():
        for path in sorted(agents_dir.glob("*.md")):
            rel = path.relative_to(repo_root).as_posix()
            entries.append((rel, f"agent__{path.stem}.md", "agent"))

    skills_dir = repo_root / "skills"
    if skills_dir.is_dir():
        for skill_md in sorted(skills_dir.glob("*/SKILL.md")):
            rel = skill_md.relative_to(repo_root).as_posix()
            entries.append((rel, f"skill__{skill_md.parent.name}.md", "skill"))

    standards_dir = repo_root / "resources" / "standards"
    if standards_dir.is_dir():
        for path in sorted(standards_dir.glob("*.md")):
            rel = path.relative_to(repo_root).as_posix()
            entries.append((rel, f"standard__{path.stem}.md", "standard"))
        packs_dir = standards_dir / "packs"
        if packs_dir.is_dir():
            for path in sorted(packs_dir.glob("*.md")):
                rel = path.relative_to(repo_root).as_posix()
                entries.append((rel, f"pack__{path.stem}.md", "pack"))

    return entries


def _rewrite_line_links(
    line: str,
    source_path: Path,
    repo_root: Path,
    repo: str,
    branch: str,
) -> str:
    """Rewrite relative Markdown links outside inline code spans to canonical GitHub URLs."""
    repo_root_resolved = repo_root.resolve()

    def replace_match(match: re.Match[str]) -> str:
        label = match.group(1)
        raw_target = match.group(2).strip()
        if not raw_target or raw_target.startswith(("#", "http://", "https://", "mailto:")):
            return match.group(0)

        if "#" in raw_target:
            path_part, anchor = raw_target.split("#", 1)
            anchor_suffix = f"#{anchor}"
        else:
            path_part = raw_target
            anchor_suffix = ""

        if not path_part:
            return match.group(0)

        resolved = (source_path.parent / path_part).resolve()
        try:
            rel_posix = resolved.relative_to(repo_root_resolved).as_posix()
        except ValueError:
            return match.group(0)

        if not resolved.exists():
            return match.group(0)

        kind = "tree" if resolved.is_dir() else "blob"
        url = f"https://github.com/{repo}/{kind}/{branch}/{rel_posix}{anchor_suffix}"
        return f"{label}({url})"

    segments = INLINE_CODE_SPLIT_RE.split(line)
    out: list[str] = []
    for idx, seg in enumerate(segments):
        if idx % 2 == 1:
            out.append(seg)
        else:
            out.append(MD_LINK_RE.sub(replace_match, seg))
    return "".join(out)


def rewrite_relative_links(
    text: str,
    source_path: Path,
    repo_root: Path,
    repo: str,
    branch: str,
) -> str:
    """Rewrite relative Markdown links outside fenced code blocks to GitHub URLs."""
    out_lines: list[str] = []
    in_fence = False
    fence_char = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_char = stripped[:3]
            out_lines.append(line)
            continue
        if in_fence:
            if stripped.startswith(fence_char):
                in_fence = False
                fence_char = ""
            out_lines.append(line)
            continue
        out_lines.append(_rewrite_line_links(line, source_path, repo_root, repo, branch))
    trailing_nl = "\n" if text.endswith("\n") else ""
    return "\n".join(out_lines) + trailing_nl


def build_expected_bundle(
    repo_root: Path,
    repo: str = DEFAULT_REPO,
    branch: str = DEFAULT_BRANCH,
    bundle_dir_name: str = DEFAULT_BUNDLE_DIR,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Build all expected gemini-sync/ files and the JSON manifest in memory."""
    sources = collect_sources(repo_root)
    manifest_blob_url = (
        f"https://github.com/{repo}/blob/{branch}/{bundle_dir_name}/SYNC_MANIFEST.md"
    )
    manifest_raw_url = (
        f"https://raw.githubusercontent.com/{repo}/{branch}/{bundle_dir_name}/sync_manifest.json"
    )

    files_out: dict[str, str] = {}
    manifest_entries: list[dict[str, Any]] = []
    tree_hash_lines: list[str] = []

    for source_rel, bundle_name, category in sources:
        source_path = repo_root / source_rel
        raw_bytes = source_path.read_bytes()
        source_sha = sha256_bytes(raw_bytes)
        source_text = raw_bytes.decode("utf-8")

        blob_url = f"https://github.com/{repo}/blob/{branch}/{source_rel}"
        raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{source_rel}"
        rewritten = rewrite_relative_links(source_text, source_path, repo_root, repo, branch)

        header = (
            "<!-- TRIP-SITTER-SYNC\n"
            f"source_path: {source_rel}\n"
            f"source_sha256: {source_sha}\n"
            f"github_blob_url: {blob_url}\n"
            f"github_raw_url: {raw_url}\n"
            f"sync_manifest_url: {manifest_blob_url}\n"
            "-->\n"
            f"> **GitHub Source**: [{source_rel}]({blob_url}) | "
            f"**Raw**: [raw]({raw_url}) | "
            f"**Source SHA-256**: `{source_sha[:16]}` | "
            f"**Sync Index**: [SYNC_MANIFEST.md]({manifest_blob_url})\n\n"
        )
        bundle_content = header + rewritten
        if not bundle_content.endswith("\n"):
            bundle_content += "\n"

        bundle_sha = sha256_text(bundle_content)
        files_out[bundle_name] = bundle_content
        tree_hash_lines.append(f"{source_rel}:{source_sha}")
        manifest_entries.append(
            {
                "bundle_file": bundle_name,
                "category": category,
                "source_path": source_rel,
                "source_sha256": source_sha,
                "source_sha256_short": source_sha[:16],
                "bundle_sha256": bundle_sha,
                "source_bytes": len(raw_bytes),
                "github_blob_url": blob_url,
                "github_raw_url": raw_url,
            }
        )

    bundle_tree_sha = sha256_text("\n".join(tree_hash_lines))

    manifest_obj: dict[str, Any] = {
        "schema_version": 1,
        "repository": repo,
        "branch": branch,
        "bundle_dir": bundle_dir_name,
        "bundle_tree_sha256": bundle_tree_sha,
        "bundle_tree_sha256_short": bundle_tree_sha[:16],
        "file_count": len(manifest_entries),
        "bundle_file_count": len(manifest_entries) + 3,
        "manifest_blob_url": manifest_blob_url,
        "manifest_raw_url": manifest_raw_url,
        "files": manifest_entries,
    }

    # Generate 00_TRIP_SITTER_GEM_INSTRUCTIONS.md
    gem_instructions = (
        "# Trip Sitter — Gemini Gem & NotebookLM System Instructions\n\n"
        f"> **Repository**: [{repo}](https://github.com/{repo}) | "
        f"**Bundle Tree SHA-256**: `{bundle_tree_sha[:16]}` | "
        f"**Live Sync Manifest**: [SYNC_MANIFEST.md]({manifest_blob_url}) | "
        f"**Live JSON**: [sync_manifest.json]({manifest_raw_url})\n\n"
        "Paste this file into your **Gemini Gem Instructions** (or attach it alongside the rest of `gemini-sync/` in **NotebookLM** or a **Google Drive** folder connected to Gemini).\n\n"
        "## Core Operating Contract\n\n"
        "1. **Role**: Act as **Trip Sitter**, a Two-Key anti-hallucination and grounding auditor for specifications, codebases, documentation, and quantitative models.\n"
        "2. **Orthogonal Audit Lenses**: When reviewing a document, evaluate it across five non-overlapping lenses defined in the attached `agent__trip-*.md` files:\n"
        "   - **QUANT** (`agent__trip-quant.md`): Units, scale mismatches, time-window conflation, denominator errors, and boundary math.\n"
        "   - **PROOF** (`agent__trip-proof.md`): Invented file paths, nonexistent CLI flags, unbacked claims, schema drift, and missing sources.\n"
        "   - **DOCS** (`agent__trip-docs.md`): Internal contradictions, corrupted edits, undefined jargon, prose walls, and ambiguous specs.\n"
        "   - **OPS** (`agent__trip-ops.md`): YAGNI over-engineering, security boundaries, unmade decisions, multi-writer collisions, and missing rollbacks.\n"
        "   - **SYNC** (`agent__trip-sync.md`): Cross-file, cross-manifest, and downstream ripple drift.\n"
        "3. **Strict Honesty & Browser-Mode Disclosure**:\n"
        "   - Browser surfaces (Gemini Web, Gems, NotebookLM) run in **single-context 5-lens advisory mode**: because you cannot execute `scripts/grounding_check.py` (Key 1) or spawn isolated zero-history subagents (Key 2), always report Key 1 and isolated Key 2 execution as `NOT_RUN` and never grant `GROUNDED -- TWO-KEY GO` without local/CI verification.\n"
        "   - Never perform unverified mental math; show formulas explicitly or request Python verification.\n"
        "   - Emit uppercase ASCII status tokens only (`GO`, `NO-GO`, `GROUNDED -- TWO-KEY GO`, `DRIFTING -- REVISE`, `HALLUCINATING -- NO-GO`, `BLOCKER`, `MAJOR`, `NIT`, `NOT_RUN`, `IN_SYNC`, `OUT_OF_SYNC`). Never emit Unicode emojis.\n\n"
        "## Exporting Runs & Evals to Your Google Sheet\n\n"
        "At the end of every review or benchmark pass, emit a compact **Spreadsheet Export Block** so the user can log the result into their linked Google Sheet from any terminal (`--link-webhook` / `telemetry_ledger.py`) or paste a Tab-Separated Values (`TSV`) row directly into `Trip_Sitter_Runs` (`16` columns) or `Eval_Calibration` (`15` columns):\n\n"
        "```bash\n"
        "# Standard /trip-check advisory run:\n"
        "python3 scripts/telemetry_ledger.py --append-run \\\n"
        "  --target \"<doc-name>\" --verdict \"<DRIFTING -- REVISE|HALLUCINATING -- NO-GO>\" \\\n"
        "  --key1-status NOT_RUN --channels-reported \"5/5 advisory (isolated NOT_RUN)\" \\\n"
        "  --blockers <N> --majors <N> --nits <N> --environment gemini-web \\\n"
        "  --summary-notes \"<one-line summary>\"\n\n"
        "# Benchmark calibration pass against evals/planted_hallucinations.json:\n"
        "python3 scripts/telemetry_ledger.py --append-eval \\\n"
        "  --model-id \"<model-name>\" --environment gemini-web \\\n"
        "  --k2-blockers-caught <0..6> --k2-blocker-fp <N> \\\n"
        "  --summary-notes \"<one-line calibration summary>\"\n"
        "```\n\n"
        "- `Trip_Sitter_Runs` TSV columns (`A:P`): `Run_ID | Timestamp_UTC | Environment | Repo | Target_Doc | Doc_SHA256 | Git_Commit | Final_Verdict | Key1_Status | Channels_Reported | Blockers | Majors | Nits | Summary_Notes | PR_or_Issue | Report_Path`\n"
        "- `Eval_Calibration` TSV columns (`A:O`): `Eval_ID | Timestamp_UTC | Environment | Model_ID | Git_Commit | Fixture | K1_Planted | K1_Caught | K1_Recall | K2_Blockers_Planted | K2_Blockers_Caught | K2_Blocker_Recall | K2_Blocker_FP | K2_Blocker_FDR | Notes`\n\n"
        "## Sync & Drift Check Protocol\n\n"
        "Every attached Trip Sitter file begins with a GitHub Source URL and a 16-character `Source SHA-256` hash.\n\n"
        "- **This bundle's fingerprint (`bundle_tree_sha256`)**: `"
        + bundle_tree_sha[:16]
        + "` (`"
        + bundle_tree_sha
        + "`)\n"
        "- **When the user asks whether your Trip Sitter files are up to date**:\n"
        "  1. Report your local `bundle_tree_sha256` (`"
        + bundle_tree_sha[:16]
        + "`) from `SYNC_MANIFEST.md`.\n"
        "  2. Direct the user to compare it with the live `bundle_tree_sha256` at "
        + manifest_raw_url
        + " (or run `python3 scripts/sync_gemini_bundle.py --check-remote --bundle-dir <local-folder>`).\n"
        "  3. If a single file is in question, cite its exact `GitHub Source` URL and `Source SHA-256` from its top banner.\n"
    )
    files_out["00_TRIP_SITTER_GEM_INSTRUCTIONS.md"] = gem_instructions

    # Generate SYNC_MANIFEST.md
    table_rows = [
        "| Category | Bundle File | Canonical Source | Source SHA-256 | GitHub Links |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    for item in manifest_entries:
        table_rows.append(
            f"| `{item['category']}` | `{item['bundle_file']}` | "
            f"`{item['source_path']}` | `{item['source_sha256_short']}` | "
            f"[source]({item['github_blob_url']}) / [raw]({item['github_raw_url']}) |"
        )

    sync_manifest_md = (
        "# Trip Sitter Gemini Sync Manifest\n\n"
        f"- **Repository**: [{repo}](https://github.com/{repo}) (branch `{branch}`)\n"
        f"- **Bundle Tree SHA-256**: `{bundle_tree_sha}` (short: `{bundle_tree_sha[:16]}`)\n"
        f"- **Synced Canonical Sources**: `{len(manifest_entries)}` (`{len(manifest_entries) + 3}` total files in `{bundle_dir_name}/`)\n"
        f"- **Live Remote Manifest (JSON)**: {manifest_raw_url}\n\n"
        "## How to Tell If Your Copy Is Out of Sync\n\n"
        "1. **Inside Gemini Web / Gems / NotebookLM**: Ask Gemini for the `Bundle Tree SHA-256` in its attached `SYNC_MANIFEST.md` and compare it against the live `bundle_tree_sha256` at "
        + manifest_raw_url
        + ". If the hashes differ, re-download `gemini-sync/` (or the latest GitHub Actions `trip-sitter-gemini-sync` zip artifact) and replace the files in your Gem or Drive folder.\n"
        "2. **From Any Terminal (Zero Dependencies)**:\n\n"
        "```bash\n"
        "# Check a downloaded or Google Drive-synced folder against live GitHub main:\n"
        "python3 scripts/sync_gemini_bundle.py --check-remote --bundle-dir /path/to/gemini-sync\n\n"
        "# Verify inside a local clone that gemini-sync/ matches canonical source files:\n"
        "python3 scripts/sync_gemini_bundle.py --verify\n"
        "```\n\n"
        "## Synced Files & Canonical GitHub Backlinks\n\n"
        + "\n".join(table_rows)
        + "\n"
    )
    files_out["SYNC_MANIFEST.md"] = sync_manifest_md
    files_out["sync_manifest.json"] = json.dumps(manifest_obj, indent=2) + "\n"

    return files_out, manifest_obj


def render_cloud_skill_mirror(source_text: str) -> str:
    """Adjust repo-relative depth from skills/<name>/SKILL.md (../../) to .agents/skills/<name>/SKILL.md (../../../)."""
    return (
        source_text.replace("](../../", "](../../../")
        .replace("`../../", "`../../../")
        .replace(" ../../", " ../../../")
    )


def sync_cloud_skills_mirror(repo_root: Path) -> list[str]:
    """Mirror skills/*/SKILL.md into .agents/skills/*/SKILL.md for Antigravity Cloud Remote Projects."""
    import shutil as _shutil  # noqa: PLC0415

    skills_dir = repo_root / "skills"
    cloud_dir = (repo_root / ".agents" / "skills").resolve()
    if not skills_dir.is_dir():
        return []
    cloud_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    expected: set[str] = set()
    for sdir in sorted(p for p in skills_dir.iterdir() if p.is_dir()):
        smd = sdir / "SKILL.md"
        if not smd.is_file():
            continue
        expected.add(sdir.name)
        target_dir = cloud_dir / sdir.name
        target_dir.mkdir(parents=True, exist_ok=True)
        target_md = target_dir / "SKILL.md"
        rendered = render_cloud_skill_mirror(smd.read_text(encoding="utf-8"))
        if not target_md.is_file() or target_md.read_text(encoding="utf-8") != rendered:
            target_md.write_text(rendered, encoding="utf-8")
            written.append(sdir.name)
    for existing in sorted(p for p in cloud_dir.iterdir() if p.is_dir()):
        if existing.name not in expected and existing.resolve().is_relative_to(cloud_dir):
            _shutil.rmtree(existing)
    return written


def _is_owned_bundle_file(path: Path) -> bool:
    """Return True if path is a generated Trip Sitter sync artifact safe to prune."""
    if path.name in ("00_TRIP_SITTER_GEM_INSTRUCTIONS.md", "SYNC_MANIFEST.md", "sync_manifest.json"):
        return True
    if path.name.startswith(("01_", "agent__", "skill__", "standard__", "pack__", "doc__")) and path.suffix == ".md":
        return True
    try:
        head = path.read_text(encoding="utf-8", errors="ignore")[:256]
        return "<!-- TRIP-SITTER-SYNC" in head
    except OSError:
        return False


def write_bundle(
    bundle_dir: Path,
    expected_files: dict[str, str],
    *,
    repo_root: Path | None = None,
) -> dict[str, Any]:
    """Write all expected files cleanly and prune orphaned Trip Sitter bundle files inside bundle_dir."""
    resolved_bundle = bundle_dir.resolve()
    if repo_root is not None:
        resolved_repo = repo_root.resolve()
        if resolved_bundle == resolved_repo or resolved_repo.is_relative_to(resolved_bundle):
            raise ValueError(
                f"Refusing to write sync bundle directly into repository root or parent directory: {resolved_bundle}"
            )

    bundle_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    removed: list[str] = []

    expected_names = set(expected_files.keys())
    for existing in sorted(bundle_dir.iterdir()):
        if existing.is_file() and existing.name not in expected_names and _is_owned_bundle_file(existing):
            existing.unlink()
            removed.append(existing.name)

    for name in sorted(expected_files.keys()):
        target = bundle_dir / name
        content = expected_files[name]
        if not target.is_file() or target.read_text(encoding="utf-8") != content:
            target.write_text(content, encoding="utf-8")
            written.append(name)

    return {
        "total_files": len(expected_files),
        "written": written,
        "removed": removed,
    }


def verify_bundle(
    repo_root: Path,
    bundle_dir: Path,
    repo: str = DEFAULT_REPO,
    branch: str = DEFAULT_BRANCH,
    bundle_dir_name: str = DEFAULT_BUNDLE_DIR,
) -> dict[str, Any]:
    """Verify bundle_dir (and .agents/skills mirror when present) matches canonical sources byte-for-byte."""
    expected_files, manifest_obj = build_expected_bundle(
        repo_root=repo_root,
        repo=repo,
        branch=branch,
        bundle_dir_name=bundle_dir_name,
    )
    errors: list[str] = []
    if not bundle_dir.is_dir():
        errors.append(f"Missing bundle directory: {bundle_dir}")
    else:
        actual_names = {p.name for p in bundle_dir.iterdir() if p.is_file()}
        expected_names = set(expected_files.keys())

        for missing in sorted(expected_names - actual_names):
            errors.append(f"MISSING_BUNDLE_FILE: {missing}")
        for extra in sorted(actual_names - expected_names):
            errors.append(f"EXTRA_BUNDLE_FILE: {extra}")
        for name in sorted(expected_names & actual_names):
            actual_text = (bundle_dir / name).read_text(encoding="utf-8")
            if actual_text != expected_files[name]:
                errors.append(f"DRIFTED_BUNDLE_FILE: {name} differs from canonical source")

    cloud_dir = repo_root / ".agents" / "skills"
    skills_dir = repo_root / "skills"
    if cloud_dir.is_dir() and skills_dir.is_dir():
        src_stems = {p.name for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file()}
        dst_stems = {p.name for p in cloud_dir.iterdir() if p.is_dir()}
        if src_stems != dst_stems:
            errors.append(
                f"CLOUD_SKILL_MIRROR_MISMATCH: .agents/skills ({sorted(dst_stems)}) != skills ({sorted(src_stems)})"
            )
        for sname in sorted(src_stems & dst_stems):
            expected_mirror = render_cloud_skill_mirror(
                (skills_dir / sname / "SKILL.md").read_text(encoding="utf-8")
            )
            dst_md = cloud_dir / sname / "SKILL.md"
            if not dst_md.is_file() or dst_md.read_text(encoding="utf-8") != expected_mirror:
                errors.append(f"DRIFTED_CLOUD_SKILL: .agents/skills/{sname}/SKILL.md differs from skills/{sname}/SKILL.md")

    ok = len(errors) == 0
    return {
        "mode": "verify",
        "status": "SYNC: IN_SYNC" if ok else "SYNC: OUT_OF_SYNC",
        "ok": ok,
        "bundle_tree_sha256": manifest_obj["bundle_tree_sha256"],
        "file_count": manifest_obj["file_count"],
        "errors": errors,
    }


def compare_manifests(local_manifest: dict[str, Any], remote_manifest: dict[str, Any]) -> dict[str, Any]:
    """Compare a local sync_manifest.json against a remote sync_manifest.json."""
    local_map = {f["bundle_file"]: f for f in local_manifest.get("files", [])}
    remote_map = {f["bundle_file"]: f for f in remote_manifest.get("files", [])}

    stale: list[dict[str, str]] = []
    missing_local: list[str] = []
    extra_local: list[str] = []

    for name in sorted(remote_map.keys()):
        if name not in local_map:
            missing_local.append(name)
        elif local_map[name].get("source_sha256") != remote_map[name].get("source_sha256"):
            stale.append(
                {
                    "bundle_file": name,
                    "source_path": remote_map[name].get("source_path", ""),
                    "local_sha256": str(local_map[name].get("source_sha256", ""))[:16],
                    "remote_sha256": str(remote_map[name].get("source_sha256", ""))[:16],
                    "github_blob_url": remote_map[name].get("github_blob_url", ""),
                }
            )

    for name in sorted(local_map.keys()):
        if name not in remote_map:
            extra_local.append(name)

    local_tree = local_manifest.get("bundle_tree_sha256", "")
    remote_tree = remote_manifest.get("bundle_tree_sha256", "")
    ok = (local_tree == remote_tree) and not stale and not missing_local and not extra_local

    return {
        "mode": "check-remote",
        "status": "SYNC: IN_SYNC" if ok else "SYNC: OUT_OF_SYNC",
        "ok": ok,
        "local_tree_sha256": local_tree[:16],
        "remote_tree_sha256": remote_tree[:16],
        "stale_files": stale,
        "missing_local": missing_local,
        "extra_local": extra_local,
    }


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        from urllib.parse import urlsplit  # noqa: PLC0415

        parsed = urlsplit(newurl)
        if parsed.scheme != "https":
            raise urllib.error.URLError(f"Blocked non-HTTPS redirect target: {parsed.scheme}://")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_remote(
    bundle_dir: Path,
    remote_url: str | None = None,
    timeout: int = 15,
    max_bytes: int = 1_048_576,
) -> dict[str, Any]:
    """Fetch remote sync_manifest.json over HTTPS and compare against local bundle_dir."""
    from urllib.parse import urlsplit  # noqa: PLC0415

    local_manifest_path = bundle_dir / "sync_manifest.json"
    if not local_manifest_path.is_file():
        return {
            "mode": "check-remote",
            "status": "SYNC: OUT_OF_SYNC",
            "ok": False,
            "error": f"Local sync_manifest.json not found at {local_manifest_path}",
        }

    local_manifest = json.loads(local_manifest_path.read_text(encoding="utf-8"))
    url = str(remote_url or local_manifest.get("manifest_raw_url") or "").strip()
    if not url:
        return {
            "mode": "check-remote",
            "status": "SYNC: OUT_OF_SYNC",
            "ok": False,
            "error": "No remote manifest URL provided or present in local sync_manifest.json",
        }

    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.netloc:
        return {
            "mode": "check-remote",
            "status": "SYNC: NOT_RUN",
            "ok": False,
            "error": f"Invalid remote manifest URL scheme '{parsed.scheme}'; only https:// is allowed.",
        }
    if remote_url is None and parsed.hostname not in ("raw.githubusercontent.com", "github.com"):
        return {
            "mode": "check-remote",
            "status": "SYNC: NOT_RUN",
            "ok": False,
            "error": f"Untrusted manifest_raw_url host '{parsed.hostname}' in local sync_manifest.json.",
        }

    req = urllib.request.Request(url, headers={"User-Agent": "trip-sitter-sync-check/0.1.0"})
    opener = urllib.request.build_opener(_HttpsOnlyRedirectHandler)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(max_bytes + 1)
            if len(raw) > max_bytes:
                raise ValueError(f"Remote manifest exceeded {max_bytes} B safety ceiling")
            remote_manifest = json.loads(raw.decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        return {
            "mode": "check-remote",
            "status": "SYNC: NOT_RUN",
            "ok": False,
            "remote_url": url,
            "error": f"Failed to fetch remote manifest: {exc}",
        }

    result = compare_manifests(local_manifest, remote_manifest)
    result["remote_url"] = url
    return result


def build_zip(
    zip_path: Path,
    expected_files: dict[str, str],
    bundle_dir_name: str = DEFAULT_BUNDLE_DIR,
    include_checker_script: bool = True,
) -> dict[str, Any]:
    """Write a deterministic zip archive of expected_files plus standalone sync verifier."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    entry_count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(expected_files.keys()):
            info = zipfile.ZipInfo(f"{bundle_dir_name}/{name}")
            info.date_time = (2026, 1, 1, 0, 0, 0)
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, expected_files[name].encode("utf-8"))
            entry_count += 1
        if include_checker_script:
            script_self = Path(__file__).resolve()
            if script_self.is_file():
                s_info = zipfile.ZipInfo("sync_gemini_bundle.py")
                s_info.date_time = (2026, 1, 1, 0, 0, 0)
                s_info.compress_type = zipfile.ZIP_DEFLATED
                zf.writestr(s_info, script_self.read_bytes())
                entry_count += 1
    return {
        "zip_path": str(zip_path),
        "zip_bytes": zip_path.stat().st_size,
        "zip_sha256": sha256_bytes(zip_path.read_bytes()),
        "entry_count": entry_count,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Trip Sitter Gemini Sync Bundle Generator & Drift Verifier"
    )
    parser.add_argument(
        "--repo-root",
        default=".",
        help="Repository root directory (default: current directory)",
    )
    parser.add_argument(
        "--bundle-dir",
        default=None,
        help="Path to gemini-sync directory (default: <repo-root>/gemini-sync)",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"GitHub owner/repo for canonical backlinks (default: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--branch",
        default=DEFAULT_BRANCH,
        help=f"Git branch for canonical backlinks (default: {DEFAULT_BRANCH})",
    )
    parser.add_argument(
        "--build",
        action="store_true",
        help="Regenerate gemini-sync/ deterministically from canonical sources",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify gemini-sync/ matches canonical sources byte-for-byte",
    )
    parser.add_argument(
        "--check-remote",
        action="store_true",
        help="Compare local sync_manifest.json against live GitHub raw manifest",
    )
    parser.add_argument(
        "--remote-url",
        default=None,
        help="Override remote sync_manifest.json URL for --check-remote",
    )
    parser.add_argument(
        "--zip",
        dest="zip_path",
        default=None,
        help="Package gemini-sync/ into a downloadable .zip archive at PATH",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON output",
    )
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    bundle_dir = Path(args.bundle_dir).resolve() if args.bundle_dir else (repo_root / DEFAULT_BUNDLE_DIR)
    bundle_dir_name = bundle_dir.name

    if not any((args.build, args.verify, args.check_remote, args.zip_path)):
        parser.print_help()
        return 2

    if args.check_remote:
        result = check_remote(bundle_dir=bundle_dir, remote_url=args.remote_url)
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["status"])
            if "error" in result:
                print(f"  ERROR: {result['error']}")
            else:
                print(
                    f"  local_tree:  {result['local_tree_sha256']}\n"
                    f"  remote_tree: {result['remote_tree_sha256']}\n"
                    f"  remote_url:  {result['remote_url']}"
                )
                for item in result["stale_files"]:
                    print(
                        f"  STALE: {item['bundle_file']} "
                        f"(local={item['local_sha256']} vs remote={item['remote_sha256']}) "
                        f"-> {item['github_blob_url']}"
                    )
                for name in result["missing_local"]:
                    print(f"  MISSING_LOCAL: {name}")
                for name in result["extra_local"]:
                    print(f"  EXTRA_LOCAL: {name}")
        return 0 if result.get("ok") else 1

    if args.build or args.zip_path:
        expected_files, manifest_obj = build_expected_bundle(
            repo_root=repo_root,
            repo=args.repo,
            branch=args.branch,
            bundle_dir_name=bundle_dir_name,
        )
        out: dict[str, Any] = {
            "status": "SYNC: BUILT",
            "ok": True,
            "bundle_tree_sha256": manifest_obj["bundle_tree_sha256"],
            "file_count": manifest_obj["file_count"],
        }
        if args.build:
            out["write"] = write_bundle(bundle_dir, expected_files, repo_root=repo_root)
            out["cloud_skills_written"] = sync_cloud_skills_mirror(repo_root)
        if args.zip_path:
            out["zip"] = build_zip(
                Path(args.zip_path).resolve(), expected_files, bundle_dir_name=bundle_dir_name
            )
        if args.json:
            print(json.dumps(out, indent=2))
        else:
            print(out["status"])
            print(f"  bundle_tree_sha256: {out['bundle_tree_sha256'][:16]}")
            print(f"  synced_sources: {out['file_count']}")
            if "write" in out:
                print(
                    f"  written: {len(out['write']['written'])}, "
                    f"removed: {len(out['write']['removed'])}"
                )
            if "zip" in out:
                print(
                    f"  zip: {out['zip']['zip_path']} "
                    f"({out['zip']['zip_bytes']} B, {out['zip']['entry_count']} entries)"
                )
        if not args.verify:
            return 0

    if args.verify:
        result = verify_bundle(
            repo_root=repo_root,
            bundle_dir=bundle_dir,
            repo=args.repo,
            branch=args.branch,
            bundle_dir_name=bundle_dir_name,
        )
        if args.json:
            print(json.dumps(result, indent=2))
        else:
            print(result["status"])
            print(f"  bundle_tree_sha256: {result['bundle_tree_sha256'][:16]}")
            print(f"  synced_sources: {result['file_count']}")
            for err in result["errors"]:
                print(f"  ERROR: {err}")
        return 0 if result["ok"] else 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
