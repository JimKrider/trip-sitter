#!/usr/bin/env python3
"""Trip Sitter Key 1 Deterministic Grounding Gate & SHA-256 Decision Ledger.

Zero-dependency Python 3.9+ CLI (stdlib only) supporting:
  --strict         Validate plugin.json, .agents manifests, skill byte budgets,
                   agent frontmatter, relative Markdown links, and repo hygiene.
  --audit-doc PATH Run deterministic Key 1 document & financial-model pre-checks.
  --seal-block     Append a SHA-256 hash-chained resolution block to a ledger.
  --verify-ledger  Cryptographically verify every block in a grounding ledger.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows fallback
    fcntl = None  # type: ignore[assignment]

MAX_SKILL_BYTES = 8192
MAX_TOTAL_SKILL_BYTES = 48000
DEFAULT_MAX_PARAGRAPH_WORDS = 120

ALLOWED_PLUGIN_KEYS = {
    "$schema",
    "name",
    "displayName",
    "description",
    "version",
    "disabled",
    "logo",
    "suggestedPrompts",
    "skills",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "extensions",
}

KEBAB_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
EMOJI_RE = re.compile(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]")
HOME_PATH_RE = re.compile(
    r"(?:(?:/Users|/home|/Volumes)/[A-Za-z0-9._-]+/|[A-Za-z]:/Users/[A-Za-z0-9._-]+/)"
)
WIN_PATH_RE = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:\\[A-Za-z0-9._-]+")
STUB_RE = re.compile(r"\b(TBD|TODO|FIXME|PLACEHOLDER)\b")
DUAL_PACKED_NUM_RE = re.compile(
    r"(?:[$€£]?\d[\d,]*(?:\.\d+)?(?:ms|us|ns|bps|kb|mb|gb|tb|kib|mib|gib|[%xXkKmMbBsS])?)"
    r"\s+/\s+"
    r"(?:[$€£]?\d[\d,]*(?:\.\d+)?(?:ms|us|ns|bps|kb|mb|gb|tb|kib|mib|gib|[%xXkKmMbBsS])?)"
)
MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
INLINE_BACKTICK_RE = re.compile(r"`([^`]+)`")
EMBEDDED_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_./:-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|md|json|yml|yaml|svg|sh|sql|csv|toml|gs))(?![A-Za-z0-9_.-])"
)

LEDGER_BLOCK_HEADER_RE = re.compile(r"^## Block #(\d{3,})\s*$")
LEDGER_FIELD_RE = re.compile(r"^- `([a-z0-9_]+)`: `(.*)`\s*$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def parse_frontmatter(text: str) -> tuple[dict[str, str] | None, str]:
    """Parse simple key: value YAML frontmatter from a Markdown file."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, text
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, text

    meta: dict[str, str] = {}
    current_key: str | None = None
    for raw in lines[1:end_idx]:
        if not raw.strip() or raw.strip().startswith("#"):
            continue
        if raw.startswith((" ", "\t")) and current_key is not None:
            meta[current_key] = (meta[current_key] + " " + raw.strip()).strip()
            continue
        if ":" in raw:
            key, val = raw.split(":", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if val in (">-", "|", ">", "|-"):
                val = ""
            meta[key] = val
            current_key = key
    body = "\n".join(lines[end_idx + 1 :])
    return meta, body


def strip_fenced_code_blocks(text: str) -> list[tuple[int, str]]:
    """Return (1-based line_number, line) pairs outside fenced code blocks."""
    result: list[tuple[int, str]] = []
    in_fence = False
    fence_char = ""
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_char = stripped[:3]
            continue
        if in_fence and stripped.startswith(fence_char):
            in_fence = False
            fence_char = ""
            continue
        if not in_fence:
            result.append((lineno, line))
    return result


def strip_inline_code(line: str) -> str:
    return re.sub(r"`[^`]*`", "", line)


def validate_strict(repo_root: Path) -> dict[str, Any]:
    """Validate plugin manifest, .agents discovery manifests, skills, agents, links, and hygiene."""
    errors: list[str] = []
    warnings: list[str] = []
    stats: dict[str, Any] = {
        "skills": {},
        "total_skill_bytes": 0,
        "agent_count": 0,
        "checked_links": 0,
    }

    # 1. Validate plugin.json
    plugin: Any = {}
    plugin_path = repo_root / "plugin.json"
    if not plugin_path.is_file():
        errors.append("Missing required manifest: plugin.json")
    else:
        try:
            plugin = json.loads(plugin_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in plugin.json: {exc}")
            plugin = {}

        if isinstance(plugin, dict):
            unknown = set(plugin.keys()) - ALLOWED_PLUGIN_KEYS
            if unknown:
                errors.append(f"Unknown top-level keys in plugin.json: {sorted(unknown)}")
            name = plugin.get("name", "")
            if not isinstance(name, str) or not KEBAB_RE.match(name):
                errors.append(f"plugin.json 'name' must be lowercase kebab-case; got: {name!r}")
            for req in ("displayName", "description", "version", "logo", "license"):
                if not plugin.get(req):
                    errors.append(f"plugin.json missing required field: '{req}'")
            logo = plugin.get("logo")
            if logo is not None:
                if not isinstance(logo, str):
                    errors.append("plugin.json 'logo' must be a string path")
                elif not (repo_root / logo).is_file():
                    errors.append(f"plugin.json logo path does not exist: {logo}")
            prompts = plugin.get("suggestedPrompts")
            if prompts is not None:
                if not isinstance(prompts, list):
                    errors.append("plugin.json 'suggestedPrompts' must be a list")
                elif len(prompts) > 3:
                    errors.append(f"plugin.json suggestedPrompts exceeds max 3 items ({len(prompts)})")

    # 2. Validate .agents/skills.json & .agents/agents.json
    for manifest_rel, expected_target in (
        (".agents/skills.json", "skills"),
        (".agents/agents.json", "agents"),
    ):
        m_path = repo_root / manifest_rel
        if not m_path.is_file():
            errors.append(f"Missing Cloud discovery manifest: {manifest_rel}")
            continue
        try:
            m_data = json.loads(m_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {manifest_rel}: {exc}")
            continue
        entries = m_data.get("entries", [])
        paths = [e.get("path") for e in entries if isinstance(e, dict)]
        if expected_target not in paths:
            errors.append(f"{manifest_rel} must declare entry path '{expected_target}'")
        for rel in paths:
            if isinstance(rel, str) and not (repo_root / rel).is_dir():
                errors.append(f"{manifest_rel} references missing directory: {rel}")

    # 3. Validate skills/*/SKILL.md
    skills_dir = repo_root / "skills"
    if not skills_dir.is_dir():
        errors.append("Missing skills/ directory")
    else:
        skill_dirs = sorted(p for p in skills_dir.iterdir() if p.is_dir())
        if not skill_dirs:
            errors.append("No skill folders found inside skills/")
        total_bytes = 0
        for sdir in skill_dirs:
            skill_md = sdir / "SKILL.md"
            if not skill_md.is_file():
                errors.append(f"Missing SKILL.md inside skills/{sdir.name}/")
                continue
            raw_bytes = skill_md.read_bytes()
            size = len(raw_bytes)
            total_bytes += size
            stats["skills"][sdir.name] = size
            if size > MAX_SKILL_BYTES:
                errors.append(
                    f"skills/{sdir.name}/SKILL.md exceeds {MAX_SKILL_BYTES} B cap ({size} B)"
                )
            text = raw_bytes.decode("utf-8", errors="replace")
            meta, _ = parse_frontmatter(text)
            if meta is None:
                errors.append(f"skills/{sdir.name}/SKILL.md missing YAML frontmatter")
            else:
                if meta.get("name") != sdir.name:
                    errors.append(
                        f"skills/{sdir.name}/SKILL.md frontmatter name {meta.get('name')!r} "
                        f"does not match folder name {sdir.name!r}"
                    )
                if not meta.get("description"):
                    errors.append(f"skills/{sdir.name}/SKILL.md missing frontmatter description")
        stats["total_skill_bytes"] = total_bytes
        if total_bytes > MAX_TOTAL_SKILL_BYTES:
            errors.append(
                f"Combined skill size ({total_bytes} B) exceeds {MAX_TOTAL_SKILL_BYTES} B cap"
            )

        cloud_skills_dir = repo_root / ".agents" / "skills"
        if cloud_skills_dir.is_dir():
            skill_stems = set(stats["skills"].keys())
            cloud_stems = {p.name for p in cloud_skills_dir.iterdir() if p.is_dir()}
            if cloud_stems != skill_stems:
                errors.append(
                    f".agents/skills/* ({sorted(cloud_stems)}) must match skills/* ({sorted(skill_stems)})"
                )
            cloud_total_bytes = 0
            for sname in sorted(skill_stems & cloud_stems):
                src_text = (skills_dir / sname / "SKILL.md").read_text(encoding="utf-8", errors="replace")
                expected_cloud = (
                    src_text.replace("](../../", "](../../../")
                    .replace("`../../", "`../../../")
                    .replace(" ../../", " ../../../")
                )
                dst_md = cloud_skills_dir / sname / "SKILL.md"
                if not dst_md.is_file() or dst_md.read_text(encoding="utf-8", errors="replace") != expected_cloud:
                    errors.append(
                        f".agents/skills/{sname}/SKILL.md drifted from skills/{sname}/SKILL.md; "
                        "run `python3 scripts/sync_gemini_bundle.py --build`"
                    )
                if dst_md.is_file():
                    c_size = len(dst_md.read_bytes())
                    cloud_total_bytes += c_size
                    if c_size > MAX_SKILL_BYTES:
                        errors.append(
                            f".agents/skills/{sname}/SKILL.md exceeds {MAX_SKILL_BYTES} B cap ({c_size} B)"
                        )
            if cloud_total_bytes > MAX_TOTAL_SKILL_BYTES:
                errors.append(
                    f"Combined .agents/skills size ({cloud_total_bytes} B) exceeds {MAX_TOTAL_SKILL_BYTES} B cap"
                )

    # 4. Validate agents/*.md
    agents_dir = repo_root / "agents"
    if not agents_dir.is_dir():
        errors.append("Missing agents/ directory")
    else:
        agent_files = sorted(agents_dir.glob("*.md"))
        stats["agent_count"] = len(agent_files)
        if not agent_files:
            errors.append("No agent files found inside agents/")
        for afile in agent_files:
            meta, _ = parse_frontmatter(afile.read_text(encoding="utf-8"))
            if meta is None:
                errors.append(f"agents/{afile.name} missing YAML frontmatter")
            else:
                if meta.get("name") != afile.stem:
                    errors.append(
                        f"agents/{afile.name} frontmatter name {meta.get('name')!r} "
                        f"does not match stem {afile.stem!r}"
                    )
                if not meta.get("description"):
                    errors.append(f"agents/{afile.name} missing frontmatter description")

    # 4b. Validate optional Gemini CLI extension manifest & commands/*.toml
    gemini_ext_path = repo_root / "gemini-extension.json"
    if gemini_ext_path.is_file():
        try:
            gext = json.loads(gemini_ext_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in gemini-extension.json: {exc}")
            gext = {}
        if isinstance(gext, dict):
            gname = gext.get("name", "")
            if not isinstance(gname, str) or not KEBAB_RE.match(gname):
                errors.append(
                    f"gemini-extension.json 'name' must be lowercase kebab-case; got: {gname!r}"
                )
            if not gext.get("version"):
                errors.append("gemini-extension.json missing required field: 'version'")
            elif isinstance(plugin, dict) and plugin.get("version") and gext.get("version") != plugin.get("version"):
                errors.append(
                    f"gemini-extension.json version ({gext.get('version')!r}) does not match "
                    f"plugin.json version ({plugin.get('version')!r})"
                )
            ctx_file = gext.get("contextFileName")
            if isinstance(ctx_file, str) and ctx_file:
                if not (repo_root / ctx_file).is_file():
                    errors.append(
                        f"gemini-extension.json contextFileName does not exist: {ctx_file}"
                    )

    commands_dir = repo_root / "commands"
    if commands_dir.is_dir():
        command_stems: set[str] = set()
        for cfile in sorted(commands_dir.glob("*.toml")):
            command_stems.add(cfile.stem)
            ctext = cfile.read_text(encoding="utf-8")
            if not re.search(r'(?m)^\s*description\s*=\s*"[^"]+"', ctext):
                errors.append(f"commands/{cfile.name} missing non-empty description string")
            if not re.search(r'(?m)^\s*prompt\s*=\s*"""', ctext) and not re.search(
                r'(?m)^\s*prompt\s*=\s*"[^"]+"', ctext
            ):
                errors.append(f"commands/{cfile.name} missing prompt string")
        skill_stems = set(stats["skills"].keys())
        if skill_stems and command_stems != skill_stems:
            missing_cmds = sorted(skill_stems - command_stems)
            extra_cmds = sorted(command_stems - skill_stems)
            if missing_cmds:
                errors.append(f"commands/*.toml missing Gemini CLI commands for skills: {missing_cmds}")
            if extra_cmds:
                errors.append(f"commands/*.toml has commands without matching skills: {extra_cmds}")

    # 5. Relative Markdown links & repo hygiene
    resolved_repo_root = repo_root.resolve()
    md_files: list[Path] = []
    for candidate in sorted(repo_root.rglob("*")):
        if not candidate.is_file():
            continue
        rel_parts = candidate.relative_to(repo_root).parts
        if any(
            p.startswith(".git")
            or p in (
                "__pycache__",
                ".worktrees",
                ".venv",
                "venv",
                ".pytest_cache",
                "node_modules",
                "dist",
                ".tripsitter",
            )
            for p in rel_parts
        ):
            continue
        if candidate.suffix == ".md":
            md_files.append(candidate)

        if candidate.suffix in (".md", ".json", ".yml", ".yaml", ".toml", ".gs", ".sh"):
            text = candidate.read_text(encoding="utf-8", errors="replace")
            rel_str = candidate.relative_to(repo_root).as_posix()
            if EMOJI_RE.search(text):
                errors.append(f"Unicode emoji prohibited in {rel_str}")
            if HOME_PATH_RE.search(text):
                errors.append(f"Hardcoded workstation home path prohibited in {rel_str}")
            if WIN_PATH_RE.search(text):
                errors.append(f"Windows backslash path prohibited in {rel_str}")

    for md_file in md_files:
        text = md_file.read_text(encoding="utf-8", errors="replace")
        rel_str = md_file.relative_to(repo_root).as_posix()
        for lineno, line in strip_fenced_code_blocks(text):
            cleaned = strip_inline_code(line)
            for match in MD_LINK_RE.finditer(cleaned):
                target = match.group(1).strip()
                if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                    continue
                target_path_str = target.split("#", 1)[0]
                if not target_path_str:
                    continue
                resolved = (md_file.parent / target_path_str).resolve()
                stats["checked_links"] += 1
                if not resolved.exists() or not resolved.is_relative_to(resolved_repo_root):
                    errors.append(
                        f"Broken relative link in {rel_str}:{lineno} -> {target}"
                    )

    status = "KEY 1: GROUNDED / GO" if not errors else "KEY 1: HALLUCINATION RISK / NO-GO"
    return {
        "mode": "strict",
        "status": status,
        "ok": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": stats,
    }


def load_ignore_globs(repo_root: Path, extra_globs: list[str] | None = None) -> list[str]:
    """Load runtime-file ignore globs from optional .tripsitterignore plus CLI flags."""
    patterns: list[str] = []
    ignore_file = repo_root / ".tripsitterignore"
    if ignore_file.is_file():
        for raw in ignore_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if line and not line.startswith("#"):
                patterns.append(line)
    if extra_globs:
        patterns.extend(p.strip() for p in extra_globs if p and p.strip())
    return patterns


def is_ignored_path(rel_path: str, ignore_globs: list[str]) -> bool:
    return any(fnmatch.fnmatch(rel_path, pattern) for pattern in ignore_globs)


def audit_document(
    doc_path: Path,
    repo_root: Path,
    max_paragraph_words: int = DEFAULT_MAX_PARAGRAPH_WORDS,
    ignore_globs: list[str] | None = None,
) -> dict[str, Any]:
    """Run Key 1 deterministic audit on a single Markdown spec or doc."""
    if not doc_path.is_file():
        return {
            "mode": "audit-doc",
            "status": "KEY 1: HALLUCINATION RISK / NO-GO",
            "ok": False,
            "doc_path": str(doc_path),
            "doc_sha256": None,
            "findings": [f"Target document does not exist: {doc_path}"],
        }

    active_ignores = load_ignore_globs(repo_root, ignore_globs)
    resolved_repo_root = repo_root.resolve()

    raw = doc_path.read_bytes()
    doc_hash = sha256_bytes(raw)
    findings: list[str] = []
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
        findings.append("ENCODING: Target document contains invalid UTF-8 byte sequences.")

    if EMOJI_RE.search(text):
        findings.append("HYGIENE: Unicode emoji detected; use uppercase ASCII status tokens only.")
    if HOME_PATH_RE.search(text):
        findings.append("HYGIENE: Hardcoded local workstation path (/Users/ or /home/ or /Volumes/) detected.")
    if WIN_PATH_RE.search(text):
        findings.append("HYGIENE: Windows backslash file path detected; use POSIX forward slashes.")

    non_fenced = strip_fenced_code_blocks(text)

    # 1. Stub markers, dual-packed numeric table cells, relative links, backticked file paths
    para_words = 0
    para_start_line = 0

    def flush_paragraph() -> None:
        nonlocal para_words, para_start_line
        if para_words > max_paragraph_words:
            findings.append(
                f"PROSE_WALL (line {para_start_line}): Paragraph has {para_words} words "
                f"(cap: {max_paragraph_words}). Break into bold-lead-in takeaways or bullets."
            )
        para_words = 0
        para_start_line = 0

    for lineno, line in non_fenced:
        stripped = line.strip()
        cleaned_no_code = strip_inline_code(line)

        # Stub check outside inline code
        stub_match = STUB_RE.search(cleaned_no_code)
        if stub_match:
            findings.append(
                f"STUB (line {lineno}): Unresolved marker '{stub_match.group(1)}' found."
            )

        # Dual-packed numeric table cells (outside inline code)
        if stripped.startswith("|") and "|" in stripped[1:]:
            is_sep = all(c in "|-: " for c in stripped)
            if not is_sep:
                cells = [c.strip() for c in stripped.strip("|").split("|")]
                for col_idx, cell in enumerate(cells):
                    cell_no_code = strip_inline_code(cell)
                    if DUAL_PACKED_NUM_RE.search(cell_no_code):
                        findings.append(
                            f"DUAL_PACKED_CELL (line {lineno}, col {col_idx}): "
                            f"Multiple slash-packed numbers in cell '{cell}'. Use one number per cell."
                        )

        # Relative Markdown links
        for match in MD_LINK_RE.finditer(cleaned_no_code):
            target = match.group(1).strip()
            if not target or target.startswith(("#", "http://", "https://", "mailto:")):
                continue
            target_clean = target.split("#", 1)[0]
            if target_clean:
                resolved_link = (doc_path.parent / target_clean).resolve()
                if not resolved_link.exists() or not resolved_link.is_relative_to(resolved_repo_root):
                    findings.append(
                        f"BROKEN_LINK (line {lineno}): Relative link target not found inside repository: {target}"
                    )

        # Backticked repo-relative file paths (including script paths inside inline commands)
        seen_line_paths: set[str] = set()
        for span_match in INLINE_BACKTICK_RE.finditer(line):
            span = span_match.group(1)
            for match in EMBEDDED_PATH_RE.finditer(span):
                rel_candidate = match.group(1)
                if rel_candidate in seen_line_paths:
                    continue
                seen_line_paths.add(rel_candidate)
                if (
                    rel_candidate.startswith(("http", "/", "..", "~", ".tripsitter/", "dist/"))
                    or "*" in rel_candidate
                    or "<" in rel_candidate
                    or ">" in rel_candidate
                ):
                    continue
                if is_ignored_path(rel_candidate, active_ignores):
                    continue
                candidate_repo = repo_root / rel_candidate
                candidate_local = doc_path.parent / rel_candidate
                if not candidate_repo.exists() and not candidate_local.exists():
                    findings.append(
                        f"MISSING_PATH (line {lineno}): Cited file path `{rel_candidate}` does not exist on disk."
                    )

        # Prose-wall accumulator
        is_non_prose = (
            not stripped
            or stripped.startswith(("#", "|", "-", "*", ">", "---"))
            or re.match(r"^\d+\.\s", stripped) is not None
        )
        if is_non_prose:
            flush_paragraph()
        else:
            if para_start_line == 0:
                para_start_line = lineno
            para_words += len(stripped.split())

    flush_paragraph()

    try:
        rel_doc_str = doc_path.resolve().relative_to(resolved_repo_root).as_posix()
    except ValueError:
        rel_doc_str = doc_path.name

    status = "KEY 1: GROUNDED / GO" if not findings else "KEY 1: HALLUCINATION RISK / NO-GO"
    return {
        "mode": "audit-doc",
        "status": status,
        "ok": len(findings) == 0,
        "doc_path": rel_doc_str,
        "doc_sha256": doc_hash,
        "findings": findings,
    }


def compute_ledger_block_hash(
    block_num: str,
    timestamp_utc: str,
    prev_hash: str,
    git_sha: str,
    doc_path: str,
    doc_sha256: str,
    summary: str,
) -> str:
    payload = "|".join(
        [block_num, timestamp_utc, prev_hash, git_sha, doc_path, doc_sha256, summary]
    )
    return sha256_bytes(payload.encode("utf-8"))


def parse_ledger(ledger_path: Path) -> list[dict[str, str]]:
    if not ledger_path.is_file():
        return []
    blocks: list[dict[str, str]] = []
    current: dict[str, str] | None = None
    for line in ledger_path.read_text(encoding="utf-8", errors="replace").splitlines():
        header_match = LEDGER_BLOCK_HEADER_RE.match(line.strip())
        if header_match:
            if current is not None:
                blocks.append(current)
            current = {"block_num": header_match.group(1)}
            continue
        if current is not None:
            field_match = LEDGER_FIELD_RE.match(line.strip())
            if field_match:
                current[field_match.group(1)] = field_match.group(2)
    if current is not None:
        blocks.append(current)
    return blocks


def verify_ledger(ledger_path: Path) -> dict[str, Any]:
    if not ledger_path.is_file():
        return {
            "mode": "verify-ledger",
            "ok": False,
            "status": "LEDGER INVALID",
            "errors": [f"Ledger file not found: {ledger_path}"],
            "block_count": 0,
        }

    blocks = parse_ledger(ledger_path)
    errors: list[str] = []
    if not blocks:
        errors.append("Ledger contains zero sealed blocks.")

    expected_prev = "GENESIS"
    required_fields = (
        "timestamp_utc",
        "prev_hash",
        "git_sha",
        "doc_path",
        "doc_sha256",
        "summary",
        "block_hash",
    )

    for idx, block in enumerate(blocks, start=1):
        expected_num = f"{idx:03d}"
        actual_num = block.get("block_num", "")
        if actual_num != expected_num:
            errors.append(f"Block sequence mismatch: expected #{expected_num}, got #{actual_num}")
        missing = [f for f in required_fields if f not in block]
        if missing:
            errors.append(f"Block #{actual_num} missing fields: {missing}")
            continue
        if block["prev_hash"] != expected_prev:
            errors.append(
                f"Block #{actual_num} prev_hash mismatch: expected {expected_prev}, "
                f"got {block['prev_hash']}"
            )
        recomputed = compute_ledger_block_hash(
            actual_num,
            block["timestamp_utc"],
            block["prev_hash"],
            block["git_sha"],
            block["doc_path"],
            block["doc_sha256"],
            block["summary"],
        )
        if block["block_hash"] != recomputed:
            errors.append(
                f"Block #{actual_num} TAMPER DETECTED: recorded {block['block_hash']} "
                f"!= recomputed {recomputed}"
            )
        expected_prev = block["block_hash"]

    return {
        "mode": "verify-ledger",
        "ok": len(errors) == 0,
        "status": "LEDGER VERIFIED" if not errors else "LEDGER TAMPERED / INVALID",
        "block_count": len(blocks),
        "head_hash": expected_prev if blocks else None,
        "errors": errors,
    }


def get_git_short_sha(repo_root: Path) -> str:
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        return out or "UNCOMMITTED"
    except (OSError, subprocess.SubprocessError):
        return "UNCOMMITTED"


@contextlib.contextmanager
def _seal_file_lock(ledger_path: Path) -> Iterator[None]:
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    lock_file = ledger_path.parent / f".{ledger_path.name}.lock"
    handle = lock_file.open("a+", encoding="utf-8")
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


def seal_block(
    ledger_path: Path,
    doc_path: Path,
    summary: str,
    repo_root: Path,
) -> dict[str, Any]:
    if not doc_path.is_file():
        return {
            "mode": "seal-block",
            "ok": False,
            "status": "SEAL FAILED",
            "errors": [f"Cannot seal missing document: {doc_path}"],
        }

    clean_summary = " ".join(summary.replace("|", "/").replace("`", "'").splitlines()).strip()
    if not clean_summary:
        return {
            "mode": "seal-block",
            "ok": False,
            "status": "SEAL FAILED",
            "errors": ["Summary must be non-empty."],
        }

    with _seal_file_lock(ledger_path):
        existing_blocks: list[dict[str, str]] = []
        if ledger_path.is_file():
            check = verify_ledger(ledger_path)
            if not check["ok"]:
                return {
                    "mode": "seal-block",
                    "ok": False,
                    "status": "SEAL REFUSED: EXISTING LEDGER INVALID",
                    "errors": check["errors"],
                }
            existing_blocks = parse_ledger(ledger_path)

        next_num = f"{len(existing_blocks) + 1:03d}"
        prev_hash = existing_blocks[-1]["block_hash"] if existing_blocks else "GENESIS"
        timestamp_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        git_sha = get_git_short_sha(repo_root)
        doc_sha = sha256_file(doc_path)
        try:
            rel_doc = doc_path.resolve().relative_to(repo_root.resolve()).as_posix()
        except ValueError:
            rel_doc = doc_path.name
        rel_doc = rel_doc.replace("|", "/")

        block_hash = compute_ledger_block_hash(
            next_num, timestamp_utc, prev_hash, git_sha, rel_doc, doc_sha, clean_summary
        )

        block_md = (
            f"\n---\n\n"
            f"## Block #{next_num}\n"
            f"- `timestamp_utc`: `{timestamp_utc}`\n"
            f"- `prev_hash`: `{prev_hash}`\n"
            f"- `git_sha`: `{git_sha}`\n"
            f"- `doc_path`: `{rel_doc}`\n"
            f"- `doc_sha256`: `{doc_sha}`\n"
            f"- `summary`: `{clean_summary}`\n"
            f"- `block_hash`: `{block_hash}`\n"
        )

        if not ledger_path.is_file():
            header = (
                "# Trip Sitter Grounding Ledger\n\n"
                "Append-only SHA-256 hash-chained log of resolved hallucinations and verified specs.\n"
            )
            ledger_path.parent.mkdir(parents=True, exist_ok=True)
            ledger_path.write_text(header + block_md, encoding="utf-8")
        else:
            with ledger_path.open("a", encoding="utf-8") as handle:
                handle.write(block_md)

    return {
        "mode": "seal-block",
        "ok": True,
        "status": "BLOCK SEALED",
        "block_num": next_num,
        "prev_hash": prev_hash,
        "git_sha": git_sha,
        "doc_path": rel_doc,
        "doc_sha256": doc_sha,
        "block_hash": block_hash,
    }


def _resolve_cli_path(raw: Path, repo_root: Path, *, must_exist: bool = True) -> Path:
    if raw.is_absolute():
        return raw.resolve()
    cwd_candidate = (Path.cwd() / raw).resolve()
    repo_candidate = (repo_root / raw).resolve()
    if must_exist:
        if cwd_candidate.exists():
            return cwd_candidate
        if repo_candidate.exists():
            return repo_candidate
        return repo_candidate
    if Path.cwd().resolve() == repo_root.resolve():
        return cwd_candidate
    return repo_candidate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Trip Sitter Key 1 Deterministic Grounding Gate & SHA-256 Ledger"
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=None,
        help="Repository root directory (defaults to plugin root for --strict, cwd for --audit-doc / --seal-block).",
    )
    parser.add_argument("--strict", action="store_true", help="Run strict plugin and repo checks.")
    parser.add_argument("--audit-doc", type=Path, help="Run Key 1 deterministic audit on a doc.")
    parser.add_argument(
        "--max-paragraph-words",
        type=int,
        default=DEFAULT_MAX_PARAGRAPH_WORDS,
        help="Maximum words per prose paragraph in --audit-doc mode.",
    )
    parser.add_argument(
        "--ignore-glob",
        action="append",
        default=[],
        help="Repeatable glob pattern for untracked runtime file paths ignored in --audit-doc mode.",
    )
    parser.add_argument("--seal-block", action="store_true", help="Seal a new hash-chained block.")
    parser.add_argument("--ledger", type=Path, help="Path to GROUNDING_LEDGER.md.")
    parser.add_argument("--doc", type=Path, help="Document path for --seal-block.")
    parser.add_argument("--summary", type=str, help="Summary string for --seal-block.")
    parser.add_argument("--verify-ledger", type=Path, help="Verify SHA-256 chain integrity.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    args = parser.parse_args(argv)
    if args.repo_root is not None:
        repo_root = args.repo_root.resolve()
    elif args.strict:
        repo_root = Path(__file__).resolve().parent.parent
    else:
        repo_root = Path.cwd().resolve()

    if args.strict:
        result = validate_strict(repo_root)
    elif args.audit_doc:
        target = _resolve_cli_path(args.audit_doc, repo_root, must_exist=True)
        result = audit_document(
            target,
            repo_root,
            args.max_paragraph_words,
            ignore_globs=args.ignore_glob,
        )
    elif args.seal_block:
        if not args.ledger or not args.doc or not args.summary:
            parser.error("--seal-block requires --ledger, --doc, and --summary")
        ledger_p = _resolve_cli_path(args.ledger, repo_root, must_exist=False)
        doc_p = _resolve_cli_path(args.doc, repo_root, must_exist=True)
        result = seal_block(ledger_p, doc_p, args.summary, repo_root)
    elif args.verify_ledger:
        ledger_p = _resolve_cli_path(args.verify_ledger, repo_root, must_exist=True)
        result = verify_ledger(ledger_p)
    else:
        parser.print_help()
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(result["status"])
        for key in ("doc_sha256", "block_num", "block_hash", "block_count", "head_hash"):
            if result.get(key) is not None:
                print(f"  {key}: {result[key]}")
        for item in result.get("errors", []) + result.get("findings", []):
            print(f"  [FAIL] {item}")
        if result.get("mode") == "strict" and result["ok"]:
            stats = result["stats"]
            print(
                f"  skills: {len(stats['skills'])} "
                f"(total {stats['total_skill_bytes']} B / {MAX_TOTAL_SKILL_BYTES} B cap)"
            )
            print(f"  agents: {stats['agent_count']}")
            print(f"  verified_links: {stats['checked_links']}")

    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
