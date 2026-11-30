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


def check_frontmatter_yaml_safety(text: str, rel_label: str) -> list[str]:
    """Flag unquoted YAML 1.2 plain-scalar hazards (e.g., ': ' inside unquoted values)."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return []
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return []
    issues: list[str] = []
    for lineno, raw in enumerate(lines[1:end_idx], start=2):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or raw.startswith((" ", "\t")):
            continue
        if ":" not in raw:
            continue
        key, val_part = raw.split(":", 1)
        val = val_part.strip()
        if not val or val in (">-", "|", ">", "|-"):
            continue
        is_quoted = (val.startswith('"') and val.endswith('"')) or (
            val.startswith("'") and val.endswith("'")
        )
        if not is_quoted and (": " in val or val.endswith(":") or val[0] in "{}[]*&!|>%@`"):
            issues.append(
                f"{rel_label}:{lineno} unquoted YAML frontmatter value for {key.strip()!r} "
                "contains ': ' or special indicator; wrap the value in double quotes for strict YAML 1.2 parsers"
            )
    return issues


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
            errors.extend(check_frontmatter_yaml_safety(text, f"skills/{sdir.name}/SKILL.md"))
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

    # 4. Validate agents/*.md & optional tiered model routing metadata
    allowed_model_tiers = {"fast", "reasoning"}
    agents_dir = repo_root / "agents"
    discovered_agent_tiers: dict[str, str] = {}
    if not agents_dir.is_dir():
        errors.append("Missing agents/ directory")
    else:
        agent_files = sorted(agents_dir.glob("*.md"))
        stats["agent_count"] = len(agent_files)
        if not agent_files:
            errors.append("No agent files found inside agents/")
        for afile in agent_files:
            atext = afile.read_text(encoding="utf-8")
            errors.extend(check_frontmatter_yaml_safety(atext, f"agents/{afile.name}"))
            meta, _ = parse_frontmatter(atext)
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
                tier = meta.get("model_tier")
                if tier is not None:
                    if tier not in allowed_model_tiers:
                        errors.append(
                            f"agents/{afile.name} invalid model_tier {tier!r}; expected {sorted(allowed_model_tiers)}"
                        )
                    else:
                        discovered_agent_tiers[afile.stem] = tier

    agents_manifest_path = repo_root / ".agents" / "agents.json"
    if agents_manifest_path.is_file() and discovered_agent_tiers:
        try:
            am_data = json.loads(agents_manifest_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            am_data = {}
        model_tiers_cfg = am_data.get("modelTiers") if isinstance(am_data, dict) else None
        if isinstance(model_tiers_cfg, dict):
            for agent_stem, cfg_obj in model_tiers_cfg.items():
                if agent_stem not in discovered_agent_tiers:
                    errors.append(f".agents/agents.json modelTiers references unknown agent: {agent_stem}")
                    continue
                if isinstance(cfg_obj, dict) and cfg_obj.get("tier") != discovered_agent_tiers[agent_stem]:
                    errors.append(
                        f".agents/agents.json modelTiers[{agent_stem!r}].tier ({cfg_obj.get('tier')!r}) "
                        f"differs from agents/{agent_stem}.md model_tier ({discovered_agent_tiers[agent_stem]!r})"
                    )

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


ALL_KEY2_CHANNELS = ("QUANT", "PROOF", "DOCS", "OPS", "SYNC")

CHANNEL_MODEL_TIERS: dict[str, dict[str, str]] = {
    "QUANT": {
        "agent": "trip-quant",
        "tier": "reasoning",
        "antigravity_model": "pro",
        "claude_model": "sonnet",
        "gemini_model": "pro",
    },
    "PROOF": {
        "agent": "trip-proof",
        "tier": "reasoning",
        "antigravity_model": "pro",
        "claude_model": "sonnet",
        "gemini_model": "pro",
    },
    "DOCS": {
        "agent": "trip-docs",
        "tier": "fast",
        "antigravity_model": "flash",
        "claude_model": "haiku",
        "gemini_model": "flash",
    },
    "OPS": {
        "agent": "trip-ops",
        "tier": "reasoning",
        "antigravity_model": "pro",
        "claude_model": "sonnet",
        "gemini_model": "pro",
    },
    "SYNC": {
        "agent": "trip-sync",
        "tier": "fast",
        "antigravity_model": "flash",
        "claude_model": "haiku",
        "gemini_model": "flash",
    },
}

QUANT_SIGNAL_RE = re.compile(
    r"(?:"
    r"[$€£]\s*\d"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:%|bps|ms|us|ns|s|sec|min|hr|kb|mb|gb|tb|kib|mib|gib|tib|x|req/s|rps|qps)\b"
    r"|\b(?:p50|p95|p99|sla|slo|recall|fdr|latency|throughput|decimal|float|sum|count|mean|median|vwap|ratio|formula|budget|cap)\b"
    r"|[A-Za-z0-9_]+\s*=\s*[-+]?\d"
    r")",
    re.IGNORECASE,
)

PROOF_SIGNAL_RE = re.compile(
    r"(?:"
    r"--[a-z0-9][a-z0-9-]*"
    r"|\b(?:argparse|sql|select|insert|upsert|primary\s+key|schema|table|column|json|yaml|parquet|csv|idempoten|concurren|lock|sha-?256|https?://)\b"
    r")",
    re.IGNORECASE,
)

OPS_SIGNAL_RE = re.compile(
    r"\b(?:"
    r"deploy|cron|schedule|trigger|webhook|secret|token|auth|oauth|permission|iam|tenant"
    r"|kubernetes|k8s|kafka|docker|container|cloud\s+run|actions|workflow|ci/cd|rollback"
    r"|kill-switch|timeout|retry|quota|rate-limit|lock|ttl|gitignore|ssrf|yagni"
    r")\b",
    re.IGNORECASE,
)

SYNC_SIGNAL_RE = re.compile(
    r"\b(?:"
    r"plugin\.json|gemini-extension\.json|skills\.json|agents\.json|sync_manifest|gemini-sync"
    r"|cross-surface|mirror|downstream|commands/|skills/|agents/|wiki"
    r")\b",
    re.IGNORECASE,
)

MANIFEST_CONFIG_SUFFIXES = (".json", ".toml", ".yml", ".yaml", ".gs")


def parse_markdown_sections(text: str) -> list[dict[str, Any]]:
    """Split a Markdown document by headings (respecting fenced code blocks) with per-section SHA-256."""
    lines = text.splitlines()
    sections: list[dict[str, Any]] = []
    in_fence = False
    fence_marker = ""
    current_heading = "_preamble"
    current_level = 0
    start_line = 1
    buf: list[str] = []

    def _flush(end_line: int) -> None:
        raw_block = "\n".join(buf)
        if not raw_block.strip() and not sections and end_line == 0:
            return
        if not raw_block.strip() and current_heading == "_preamble":
            return
        has_table = any(
            ln.lstrip().startswith("|") and "|" in ln.lstrip()[1:]
            for ln in buf
        )
        sections.append(
            {
                "index": len(sections),
                "heading": current_heading,
                "level": current_level,
                "start_line": start_line,
                "end_line": max(start_line, end_line),
                "sha256": sha256_bytes(raw_block.encode("utf-8")),
                "byte_len": len(raw_block.encode("utf-8")),
                "has_table": has_table,
                "content": raw_block,
            }
        )

    for idx, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_marker = stripped[:3]
            buf.append(line)
            continue
        if in_fence and stripped.startswith(fence_marker):
            in_fence = False
            fence_marker = ""
            buf.append(line)
            continue
        if not in_fence:
            m = re.match(r"^(#{1,6})\s+(.*)$", line)
            if m:
                if buf:
                    _flush(idx - 1)
                current_level = len(m.group(1))
                current_heading = m.group(2).strip()
                start_line = idx
                buf = [line]
                continue
        buf.append(line)

    if buf:
        _flush(len(lines))

    if not sections:
        sections.append(
            {
                "index": 0,
                "heading": "_document",
                "level": 0,
                "start_line": 1,
                "end_line": max(1, len(lines)),
                "sha256": sha256_bytes(text.encode("utf-8")),
                "byte_len": len(text.encode("utf-8")),
                "has_table": False,
                "content": text,
            }
        )
    return sections


def compute_section_hashes(text: str) -> dict[str, str]:
    """Return deterministic `{section_key: sha256}` mapping for Pass 2+ dirty-section tracking."""
    parsed = parse_markdown_sections(text)
    out: dict[str, str] = {}
    counts: dict[str, int] = {}
    for sec in parsed:
        base = sec["heading"]
        counts[base] = counts.get(base, 0) + 1
        key = base if counts[base] == 1 else f"{base}#{counts[base]}"
        out[key] = sec["sha256"]
    return out


def _section_channels(sec: dict[str, Any]) -> set[str]:
    """Classify which Key 2 channels apply to a given Markdown section."""
    content = str(sec["content"])
    matched: set[str] = {"DOCS"}
    if sec.get("has_table") or QUANT_SIGNAL_RE.search(content):
        matched.add("QUANT")
    if EMBEDDED_PATH_RE.search(content) or PROOF_SIGNAL_RE.search(content):
        matched.add("PROOF")
    if OPS_SIGNAL_RE.search(content):
        matched.add("OPS")
    if SYNC_SIGNAL_RE.search(content):
        matched.add("SYNC")
    return matched


def _inspect_git_diff_context(
    doc_path: Path,
    repo_root: Path,
    diff_base: str | None = None,
) -> dict[str, Any]:
    """Inspect git status and optional diff hunks to scope channel routing with zero LLM tokens."""
    info: dict[str, Any] = {
        "git_available": False,
        "changed_files": [],
        "has_sibling_changes": False,
        "has_manifest_or_workflow_changes": False,
        "doc_diff_added_text": "",
        "changed_line_numbers": [],
    }
    try:
        rel_doc = doc_path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel_doc = doc_path.name

    try:
        if diff_base:
            name_out = subprocess.check_output(
                ["git", "-C", str(repo_root), "diff", "--name-only", diff_base],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            )
            changed = [ln.strip() for ln in name_out.splitlines() if ln.strip()]
            diff_cmd = ["git", "-C", str(repo_root), "diff", "-U0", diff_base, "--", rel_doc]
        else:
            status_out = subprocess.check_output(
                ["git", "-C", str(repo_root), "status", "--porcelain"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=5,
            )
            changed = []
            for raw in status_out.splitlines():
                if len(raw) >= 4:
                    path_part = raw[3:].strip().split(" -> ")[-1].strip('"')
                    if path_part:
                        changed.append(path_part)
            diff_cmd = ["git", "-C", str(repo_root), "diff", "-U0", "HEAD", "--", rel_doc]

        info["git_available"] = True
        runtime_prefixes = (
            ".tripsitter/",
            ".tripsitter.json",
            "trip_check_report.md",
            "trip_drift_report.md",
            "concepts_brief.md",
        )
        info["changed_files"] = sorted(
            {f for f in changed if not f.startswith(runtime_prefixes)}
        )
        siblings = [f for f in info["changed_files"] if f != rel_doc]
        info["has_sibling_changes"] = len(siblings) > 0
        info["has_manifest_or_workflow_changes"] = any(
            f.endswith(MANIFEST_CONFIG_SUFFIXES)
            or f.startswith((".github/", ".agents/", "commands/", "skills/", "agents/", "gemini-sync/"))
            for f in siblings
        )

        diff_out = subprocess.check_output(
            diff_cmd,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        added_lines: list[str] = []
        changed_linenos: list[int] = []
        for raw_ln in diff_out.splitlines():
            hunk = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", raw_ln)
            if hunk:
                start_l = int(hunk.group(1))
                count_l = int(hunk.group(2)) if hunk.group(2) is not None else 1
                changed_linenos.extend(range(start_l, start_l + max(1, count_l)))
            elif raw_ln.startswith("+") and not raw_ln.startswith("+++"):
                added_lines.append(raw_ln[1:])
        info["doc_diff_added_text"] = "\n".join(added_lines)
        info["changed_line_numbers"] = sorted(set(changed_linenos))
    except (OSError, subprocess.SubprocessError):
        pass
    return info


def _load_prior_run_for_doc(
    repo_root: Path,
    rel_doc: str,
    runs_ledger_path: Path | None = None,
) -> dict[str, Any] | None:
    ledger_file = runs_ledger_path or (repo_root / ".tripsitter" / "runs.jsonl")
    if not ledger_file.is_file():
        return None
    matched: dict[str, Any] | None = None
    for raw in ledger_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and str(obj.get("target_doc") or "") == rel_doc:
            matched = obj
    return matched


def plan_channels_and_slices(
    doc_path: Path,
    repo_root: Path,
    *,
    key1_ok: bool,
    abort_on_key1_fail: bool = False,
    diff_base: str | None = None,
    failed_only: bool = False,
    runs_ledger_path: Path | None = None,
    emit_slices_dir: Path | None = None,
) -> dict[str, Any]:
    """Build a zero-token deterministic channel routing, model-tier, and section-slice plan."""
    try:
        rel_doc = doc_path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        rel_doc = doc_path.name

    raw_text = doc_path.read_text(encoding="utf-8", errors="replace") if doc_path.is_file() else ""
    total_bytes = len(raw_text.encode("utf-8"))
    sections = parse_markdown_sections(raw_text) if raw_text else []
    section_hashes = compute_section_hashes(raw_text) if raw_text else {}

    # 1. Hard Fail-Fast Gate After Key 1
    if abort_on_key1_fail and not key1_ok:
        decisions = {
            ch: {
                "channel": ch,
                "required": False,
                "status": "SKIPPED_KEY1_FAIL",
                "reason": "Key 1 deterministic gate returned NO-GO; aborted before spending LLM tokens.",
                **CHANNEL_MODEL_TIERS[ch],
            }
            for ch in ALL_KEY2_CHANNELS
        }
        return {
            "aborted_on_key1_fail": True,
            "key2_gate_status": "SKIPPED_KEY1_FAIL",
            "required_channels": [],
            "skipped_channels": list(ALL_KEY2_CHANNELS),
            "decisions": decisions,
            "section_count": len(sections),
            "section_hashes": section_hashes,
            "slices": {},
        }

    git_ctx = _inspect_git_diff_context(doc_path, repo_root, diff_base=diff_base)
    diff_scoped = bool(diff_base and git_ctx["changed_line_numbers"])
    changed_line_set = set(git_ctx["changed_line_numbers"])

    if diff_scoped:
        active_sections = [
            s
            for s in sections
            if any(ln in changed_line_set for ln in range(s["start_line"], s["end_line"] + 1))
        ] or sections
        inspection_text = git_ctx["doc_diff_added_text"] or "\n\n".join(s["content"] for s in active_sections)
    else:
        active_sections = sections
        inspection_text = raw_text

    # 2. Deterministic Channel Router Signals
    reasons: dict[str, str] = {}
    routed_required: set[str] = {"DOCS"}
    reasons["DOCS"] = "Prose clarity, internal consistency, and acronym check (fast flash/haiku tier)."

    has_quant = any(s.get("has_table") for s in active_sections) or bool(QUANT_SIGNAL_RE.search(inspection_text))
    if has_quant:
        routed_required.add("QUANT")
        reasons["QUANT"] = "Detected numeric scalars, units, formulas, or Markdown tables."
    else:
        reasons["QUANT"] = "No numbers, formulas, currency, or tables in active scope."

    has_proof = bool(EMBEDDED_PATH_RE.search(inspection_text) or PROOF_SIGNAL_RE.search(inspection_text))
    if has_proof:
        routed_required.add("PROOF")
        reasons["PROOF"] = "Detected repository file paths, CLI flags, schemas, concurrency, or external URLs."
    else:
        reasons["PROOF"] = "No code paths, CLI flags, schemas, or external citations touched."

    has_ops = bool(OPS_SIGNAL_RE.search(inspection_text))
    if has_ops:
        routed_required.add("OPS")
        reasons["OPS"] = "Detected deployment, cron/trigger, auth/secret, or operational/rollback terms."
    else:
        reasons["OPS"] = "No deployment, cron, auth, infra, or rollback sections touched."

    has_sync = (
        git_ctx["has_sibling_changes"]
        or git_ctx["has_manifest_or_workflow_changes"]
        or bool(SYNC_SIGNAL_RE.search(inspection_text))
    )
    if has_sync:
        routed_required.add("SYNC")
        reasons["SYNC"] = "Detected sibling file edits or cross-surface manifest/workflow references."
    else:
        reasons["SYNC"] = "Self-contained single-file draft with no sibling manifest/config edits."

    # Map each channel to its relevant Markdown sections (Section-Sliced Context)
    section_channel_map: dict[int, set[str]] = {
        s["index"]: _section_channels(s) for s in sections
    }

    # 3. Incremental Dirty-Channel Re-Runs on Pass 2+ (--failed-only / --recheck)
    prior_run = _load_prior_run_for_doc(repo_root, rel_doc, runs_ledger_path) if failed_only else None
    dirty_section_keys: set[str] = set()
    dirty_channels_from_edits: set[str] = set()
    failed_prior_channels: set[str] = set()

    if failed_only and prior_run is not None:
        prior_hashes = prior_run.get("section_hashes") or {}
        if isinstance(prior_hashes, dict) and prior_hashes:
            all_keys = set(prior_hashes.keys()) | set(section_hashes.keys())
            dirty_section_keys = {k for k in all_keys if prior_hashes.get(k) != section_hashes.get(k)}
            if dirty_section_keys:
                counts: dict[str, int] = {}
                for s in sections:
                    base = s["heading"]
                    counts[base] = counts.get(base, 0) + 1
                    s_key = base if counts[base] == 1 else f"{base}#{counts[base]}"
                    if s_key in dirty_section_keys:
                        dirty_channels_from_edits.update(section_channel_map[s["index"]])
                if git_ctx["has_sibling_changes"]:
                    dirty_channels_from_edits.add("SYNC")
        elif str(prior_run.get("doc_sha256") or "") != sha256_bytes(raw_text.encode("utf-8")):
            # Prior run had no section_hashes and document changed -> treat routed channels as dirty
            dirty_channels_from_edits.update(routed_required)

        for ch_entry in prior_run.get("channels") or []:
            if not isinstance(ch_entry, dict):
                continue
            ch_name = str(ch_entry.get("channel") or "").upper()
            if ch_name not in ALL_KEY2_CHANNELS:
                continue
            ch_stat = str(ch_entry.get("status") or "GO").upper()
            b_cnt = int(ch_entry.get("blockers", 0))
            m_cnt = int(ch_entry.get("majors", 0))
            if ch_stat in ("NO-GO", "NOT_RUN", "SKIPPED_KEY1_FAIL") or b_cnt > 0 or m_cnt > 0:
                failed_prior_channels.add(ch_name)

        # Fallback if prior run had blockers/majors but omitted per-channel rows
        if not (prior_run.get("channels") or []) and (
            int(prior_run.get("blockers", 0)) > 0
            or int(prior_run.get("majors", 0)) > 0
            or str(prior_run.get("final_verdict", "")) != "GROUNDED -- TWO-KEY GO"
        ):
            failed_prior_channels.update(routed_required)

    decisions: dict[str, dict[str, Any]] = {}
    required_list: list[str] = []
    skipped_list: list[str] = []

    for ch in ALL_KEY2_CHANNELS:
        tier_meta = CHANNEL_MODEL_TIERS[ch]
        if ch not in routed_required:
            decisions[ch] = {
                "channel": ch,
                "required": False,
                "status": "SKIPPED_ROUTER",
                "reason": reasons[ch],
                **tier_meta,
            }
            skipped_list.append(ch)
            continue

        if failed_only and prior_run is not None:
            needs_rerun = (ch in failed_prior_channels) or (ch in dirty_channels_from_edits)
            if not needs_rerun:
                decisions[ch] = {
                    "channel": ch,
                    "required": False,
                    "status": "SKIPPED_CLEAN_CACHE",
                    "reason": f"Passed on prior run ({prior_run.get('run_id')}) and relevant section SHA-256 digests are unchanged.",
                    **tier_meta,
                }
                skipped_list.append(ch)
                continue
            rerun_why = []
            if ch in failed_prior_channels:
                rerun_why.append(f"had open findings/NO-GO in {prior_run.get('run_id')}")
            if ch in dirty_channels_from_edits:
                rerun_why.append(f"edited sections: {sorted(dirty_section_keys)}")
            reason_str = f"Re-check triggered ({'; '.join(rerun_why)})."
        else:
            reason_str = reasons[ch]

        decisions[ch] = {
            "channel": ch,
            "required": True,
            "status": "REQUIRED",
            "reason": reason_str,
            **tier_meta,
        }
        required_list.append(ch)

    # 4. Build Diff-Scoped & Section-Sliced Payloads
    slices_meta: dict[str, dict[str, Any]] = {}
    if emit_slices_dir is not None:
        emit_slices_dir.mkdir(parents=True, exist_ok=True)

    candidate_pool = active_sections if diff_scoped else sections
    # Always include preamble/title section (index 0) for document framing if small
    preamble_sec = sections[0] if sections and sections[0]["byte_len"] <= 2048 else None

    for ch in ALL_KEY2_CHANNELS:
        if ch == "DOCS":
            chosen_secs = list(candidate_pool)
        else:
            chosen_secs = [s for s in candidate_pool if ch in section_channel_map[s["index"]]]
            if preamble_sec is not None and all(s["index"] != 0 for s in chosen_secs):
                chosen_secs = [preamble_sec, *chosen_secs]

        header_lines = [
            f"<!-- TRIP-SITTER SECTION SLICE | channel={ch} | target={rel_doc} | model_tier={CHANNEL_MODEL_TIERS[ch]['tier']} -->",
            f"# Scoped Audit Slice for `{ch}` (`{rel_doc}`)",
            f"- Included sections: `{len(chosen_secs)}/{len(sections)}`",
        ]
        if ch == "SYNC" and git_ctx["changed_files"]:
            header_lines.append(f"- Modified repository files: `{', '.join(git_ctx['changed_files'][:20])}`")
        header_lines.append("")

        body_blocks = [
            f"<!-- lines {s['start_line']}-{s['end_line']} | sha256={s['sha256'][:12]} -->\n{s['content']}"
            for s in chosen_secs
        ]
        slice_text = "\n\n".join(header_lines) + ("\n\n".join(body_blocks) if body_blocks else "(No relevant sections matched.)") + "\n"
        slice_bytes = len(slice_text.encode("utf-8"))
        savings_pct = round(max(0.0, (1.0 - (min(slice_bytes, total_bytes) / total_bytes)) * 100.0), 1) if total_bytes else 0.0

        slice_entry: dict[str, Any] = {
            "channel": ch,
            "included_sections": [s["heading"] for s in chosen_secs],
            "section_count": len(chosen_secs),
            "total_sections": len(sections),
            "slice_bytes": slice_bytes,
            "full_doc_bytes": total_bytes,
            "context_reduction_pct": savings_pct,
        }
        if emit_slices_dir is not None and decisions[ch]["required"]:
            out_file = emit_slices_dir / f"slice__{ch.lower()}.md"
            out_file.write_text(slice_text, encoding="utf-8")
            slice_entry["slice_file"] = str(out_file)
        slices_meta[ch] = slice_entry

    return {
        "aborted_on_key1_fail": False,
        "key2_gate_status": "READY" if required_list else "ALL_CLEAN_CACHED",
        "diff_scoped": diff_scoped,
        "recheck_mode": bool(failed_only),
        "prior_run_id": prior_run.get("run_id") if prior_run else None,
        "dirty_sections": sorted(dirty_section_keys),
        "required_channels": required_list,
        "skipped_channels": skipped_list,
        "decisions": decisions,
        "section_count": len(sections),
        "section_hashes": section_hashes,
        "slices": slices_meta,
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
        description="Trip Sitter Key 1 Deterministic Grounding Gate, Channel Router & SHA-256 Ledger"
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
        "--abort-on-key1-fail",
        action="store_true",
        help="Short-circuit immediately if Key 1 fails, marking all Key 2 channels SKIPPED_KEY1_FAIL (0 LLM tokens).",
    )
    parser.add_argument(
        "--plan-channels",
        action="store_true",
        help="Compute deterministic Key 2 channel routing, model tiers, and per-section SHA-256 hashes.",
    )
    parser.add_argument(
        "--emit-slices",
        type=Path,
        default=None,
        help="Write section-sliced Markdown inputs (slice__<channel>.md) for required Key 2 channels into DIR.",
    )
    parser.add_argument(
        "--failed-only",
        "--recheck",
        dest="failed_only",
        action="store_true",
        help="Pass 2+ incremental mode: re-run only channels that failed previously or whose section SHA-256 changed.",
    )
    parser.add_argument(
        "--diff-base",
        type=str,
        default=None,
        help="Optional Git ref (e.g., HEAD or origin/main) to scope routing and slices to changed sections.",
    )
    parser.add_argument(
        "--runs-ledger",
        type=Path,
        default=None,
        help="Optional path to .tripsitter/runs.jsonl for --failed-only / --recheck cache lookup.",
    )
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
        want_routing = bool(
            args.abort_on_key1_fail
            or args.plan_channels
            or args.emit_slices is not None
            or args.failed_only
            or args.diff_base
        )
        if want_routing:
            slices_dir = (
                _resolve_cli_path(args.emit_slices, repo_root, must_exist=False)
                if args.emit_slices is not None
                else None
            )
            runs_ledger = (
                _resolve_cli_path(args.runs_ledger, repo_root, must_exist=False)
                if args.runs_ledger is not None
                else None
            )
            result["routing_plan"] = plan_channels_and_slices(
                target,
                repo_root,
                key1_ok=bool(result["ok"]),
                abort_on_key1_fail=bool(args.abort_on_key1_fail),
                diff_base=args.diff_base,
                failed_only=bool(args.failed_only),
                runs_ledger_path=runs_ledger,
                emit_slices_dir=slices_dir,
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
        plan = result.get("routing_plan")
        if isinstance(plan, dict):
            print(f"  key2_gate: {plan['key2_gate_status']}")
            print(f"  required_channels: {plan['required_channels']}")
            print(f"  skipped_channels:  {plan['skipped_channels']}")
            for ch in ALL_KEY2_CHANNELS:
                dec = plan["decisions"][ch]
                sl = plan.get("slices", {}).get(ch, {})
                sec_info = (
                    f" | sections={sl.get('section_count')}/{sl.get('total_sections')} ({sl.get('slice_bytes')} B)"
                    if sl
                    else ""
                )
                print(f"    - {ch:5s} [{dec['tier']:9s}]: {dec['status']}{sec_info} -- {dec['reason']}")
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
