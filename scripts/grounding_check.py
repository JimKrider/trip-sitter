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
import ast
import builtins
import contextlib
import csv
import datetime as dt
import fnmatch
import hashlib
import json
import os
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
DEFAULT_GLOSSARY_HEADING_REGEX = r"(?i)(?:\bglossary\b|\b(?:acronym|term|identifier|code)\b.*\bkey\b)"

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
PY_SYMBOL_REF_RE = re.compile(
    r"(?<![A-Za-z0-9_./:-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.py)::([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)?)"
)
CLI_LONG_FLAG_RE = re.compile(r"(?<![A-Za-z0-9_-])(--[a-z0-9][a-z0-9-]*)(?![A-Za-z0-9_-])")
SCALAR_NODE_RE = re.compile(
    r"(?:"
    r"[$€£]\d[\d,]*(?:\.\d+)?[KMBTkmbt]?"
    r"|\b\d[\d,]*(?:\.\d+)?\s*(?:%|bps\b|ms\b|us\b|ns\b|s\b|sec\b|m\b|min\b|h\b|hr\b|d\b|kb\b|mb\b|gb\b|tb\b|kib\b|mib\b|gib\b|tib\b|b\b|x\b|rps\b|qps\b)"
    r")",
    re.IGNORECASE,
)
EQUATION_NODE_RE = re.compile(
    r"(?:"
    r"(?:\b[A-Za-z_][A-Za-z0-9_]*|\b\d[\d,.\s()/*+-]*)\s*(?:==|!=|<=|>=|=)\s*[-+$€£(]?\s*\d[\d,./\s*+-]*(?:%|bps\b|ms\b|s\b|b\b|kb\b|mb\b|gb\b|x\b)?"
    r"|(?:<=|>=|<|>)\s*\d[\d,]*(?:\.\d+)?\s*(?:%|bps\b|ms\b|s\b|b\b|kb\b|mb\b|gb\b|kib\b|mib\b|x\b)"
    r")",
    re.IGNORECASE,
)
ACRONYM_TOKEN_RE = re.compile(r"\b([A-Z](?:[A-Z0-9]{1,9}(?:-[A-Z0-9]{1,6})?|-[A-Z0-9]{2,8}))\b")
FLUFF_QUALIFIER_RE = re.compile(
    r"\b(seamless(?:ly)?|robust|blazingly\s+fast|effortless(?:ly)?|resilient|appropriately|gracefully|as\s+needed)\b",
    re.IGNORECASE,
)

COMMON_ACRONYMS = {
    "AI", "ADC", "API", "ASCII", "AST", "AWS", "BMP", "CAISO", "CAS", "CEX", "CI", "CD",
    "CIK", "CIO", "CLI", "COO", "COT", "CPU", "CRM", "CSS", "CST", "CSV", "CUSIP", "DAT",
    "DB", "DC", "DIR", "DNS", "DOC", "DOCS", "DOGE", "DPI", "DTI", "DXY", "EGM", "EIA",
    "EOF", "ERCOT", "ERP", "ET", "ETF", "EXIF", "FAIL", "FALSE", "FDR", "FIGI", "FIXME",
    "FOF", "FP", "FTS", "FX", "GAS", "GB", "GCP", "GEX", "GFM", "GHA", "GIB", "GIT", "GO", "GPS",
    "GPU", "GUI", "HEAD", "HEIC", "HN", "HPC", "HR", "HTML", "HTTP", "HTTPS", "IAM", "ID",
    "IDE", "IEEE", "IEEE-754", "II", "III", "INFO", "IO", "IP", "IPI", "IPTC", "ISO", "IV",
    "JSON", "JSONL", "JWT", "KB", "KIB", "KPI", "LEI", "LLC", "LLM", "L1", "L2", "MAC",
    "MAIN", "MAJOR", "MB", "MCP", "MD", "MIB", "MISO", "ML", "MNAV", "MP", "MS", "MVP",
    "NA", "NARA", "NAV", "NIT", "NITS", "NO", "NO-GO", "NONE", "NULL", "NYC", "OAUTH",
    "OCC", "OK", "OMML", "OPS", "ORM", "OS", "OSS", "PA", "PASS", "PDF", "PII", "PJM",
    "PNG", "POSIX", "PR", "PRO", "PROOF", "QPS", "QUANT", "RAM", "REST", "REV", "RGB",
    "RND", "RPC", "RPS", "RRP", "RSS", "SAAS", "SAP", "SDD", "SDK", "SDR", "SEC", "SEM",
    "SEO", "SHA", "SHA-256", "SHACL", "SHT", "SK", "SLA", "SLO", "SQL", "SSH", "SSL",
    "SSO", "SSRF", "STUB", "SVG", "SYNC", "TB", "TBD", "TCP", "TEXT", "TGA", "TIB", "TIC",
    "TLS", "TODO", "TOC", "TOML", "TP", "TRIZ", "TSV", "TTL", "UI", "UK", "URI", "URL",
    "US", "USA", "USB", "USD", "UTC", "UTF", "UTF-8", "UTF-16", "UTXO", "UUID", "V1", "V2",
    "V4", "VIP", "VM", "VPC", "VPS", "VWAP", "WARN", "WASM", "WIN", "WMT", "XML", "XSS", "YAGNI",
    "YAML",
}

_PY_AST_CACHE: dict[tuple[str, int], dict[str, Any]] = {}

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


def extract_python_ast_surface(py_path: Path) -> dict[str, Any]:
    """Deterministically parse functions, classes, constants, and argparse flags from a Python file."""
    resolved = py_path.resolve()
    try:
        mtime_ns = resolved.stat().st_mtime_ns
    except OSError:
        return {
            "parse_ok": False,
            "functions": {},
            "classes": {},
            "constants": [],
            "cli_flags": [],
            "closed_argparse": False,
        }
    cache_key = (str(resolved), mtime_ns)
    cached = _PY_AST_CACHE.get(cache_key)
    if cached is not None:
        return cached

    try:
        source = resolved.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(resolved))
    except SyntaxError:
        surface = {
            "parse_ok": False,
            "functions": {},
            "classes": {},
            "constants": [],
            "cli_flags": [],
            "closed_argparse": False,
        }
        _PY_AST_CACHE[cache_key] = surface
        return surface

    functions: dict[str, list[int]] = {}
    classes: dict[str, list[int]] = {}
    constants: set[str] = set()
    cli_flags: set[str] = set()
    imports_argparse = False
    uses_parse_known = False
    dynamic_add_arg = False

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            functions[node.name] = [node.lineno, end_ln]
        elif isinstance(node, ast.ClassDef):
            end_ln = getattr(node, "end_lineno", node.lineno) or node.lineno
            classes[node.name] = [node.lineno, end_ln]
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    m_end = getattr(item, "end_lineno", item.lineno) or item.lineno
                    functions[f"{node.name}.{item.name}"] = [item.lineno, m_end]
                    functions.setdefault(item.name, [item.lineno, m_end])
        elif isinstance(node, ast.Assign):
            for tgt in node.targets:
                if isinstance(tgt, ast.Name):
                    constants.add(tgt.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            constants.add(node.target.id)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(alias.name == "argparse" for alias in node.names):
                imports_argparse = True
        elif isinstance(node, ast.ImportFrom):
            if node.module == "argparse":
                imports_argparse = True
        elif isinstance(node, ast.Call):
            attr_name = node.func.attr if isinstance(node.func, ast.Attribute) else None
            if attr_name == "parse_known_args":
                uses_parse_known = True
            elif attr_name == "add_argument":
                for arg in node.args:
                    if isinstance(arg, ast.Starred):
                        dynamic_add_arg = True
                    elif isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        if arg.value.startswith("--") and len(arg.value) > 2:
                            cli_flags.add(arg.value.split("=", 1)[0])
                    else:
                        dynamic_add_arg = True

    closed_argparse = bool(
        imports_argparse and cli_flags and not uses_parse_known and not dynamic_add_arg
    )
    if closed_argparse:
        cli_flags.add("--help")

    surface = {
        "parse_ok": True,
        "functions": functions,
        "classes": classes,
        "constants": sorted(constants),
        "cli_flags": sorted(cli_flags),
        "closed_argparse": closed_argparse,
    }
    _PY_AST_CACHE[cache_key] = surface
    return surface


def _resolve_repo_py_script(raw_script: str, doc_path: Path, repo_root: Path) -> Path | None:
    """Resolve a `.py` path (including `<plugin-root>/...` placeholders when inside that repo) inside `repo_root`."""
    cleaned = raw_script.strip().strip("\"'")
    for prefix in ("<plugin-root>/", "<extension-root>/", "<trip-sitter>/", "./"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :]
            break
    if not cleaned or "<" in cleaned or ">" in cleaned or "*" in cleaned:
        return None
    resolved_root = repo_root.resolve()
    for candidate in (repo_root / cleaned, doc_path.parent / cleaned):
        if candidate.is_file() and candidate.suffix == ".py":
            resolved = candidate.resolve()
            if resolved.is_relative_to(resolved_root):
                return resolved
    return None


def _extract_fenced_shell_commands(text: str) -> list[tuple[int, str]]:
    """Extract logical shell lines (joining trailing backslash continuations) from fenced shell blocks."""
    commands: list[tuple[int, str]] = []
    in_fence = False
    is_shell_fence = False
    fence_marker = ""
    acc_lines: list[str] = []
    acc_start = 0

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        stripped = raw_line.lstrip()
        if not in_fence and (stripped.startswith("```") or stripped.startswith("~~~")):
            in_fence = True
            fence_marker = stripped[:3]
            lang = stripped[3:].strip().lower().split()[0] if stripped[3:].strip() else ""
            is_shell_fence = lang in ("bash", "sh", "shell", "zsh", "console")
            continue
        if in_fence and stripped.startswith(fence_marker):
            if acc_lines:
                commands.append((acc_start, " ".join(acc_lines)))
                acc_lines = []
            in_fence = False
            is_shell_fence = False
            fence_marker = ""
            continue
        if in_fence and is_shell_fence:
            code_line = raw_line.strip()
            if not code_line or code_line.startswith("#"):
                if acc_lines:
                    commands.append((acc_start, " ".join(acc_lines)))
                    acc_lines = []
                continue
            if code_line.startswith("$ "):
                code_line = code_line[2:].lstrip()
            if not acc_lines:
                acc_start = lineno
            if code_line.endswith("\\"):
                acc_lines.append(code_line[:-1].strip())
            else:
                acc_lines.append(code_line)
                commands.append((acc_start, " ".join(acc_lines)))
                acc_lines = []

    if acc_lines:
        commands.append((acc_start, " ".join(acc_lines)))
    return commands


def _audit_ast_cli_and_symbols(
    text: str,
    non_fenced: list[tuple[int, str]],
    doc_path: Path,
    repo_root: Path,
    active_ignores: list[str],
) -> list[str]:
    """Verify CLI flags and `file.py::Symbol` references against Python ASTs of existing repository files."""
    findings: list[str] = []
    resolved_root = repo_root.resolve()
    seen_findings: set[str] = set()

    # 1. Explicit `path/to/module.py::Symbol` references in inline backticks
    for lineno, line in non_fenced:
        for span_match in INLINE_BACKTICK_RE.finditer(line):
            span = span_match.group(1)
            for sym_match in PY_SYMBOL_REF_RE.finditer(span):
                raw_py, sym_name = sym_match.group(1), sym_match.group(2)
                if is_ignored_path(raw_py, active_ignores):
                    continue
                resolved_py = _resolve_repo_py_script(raw_py, doc_path, repo_root)
                if resolved_py is None:
                    continue
                surface = extract_python_ast_surface(resolved_py)
                if not surface["parse_ok"]:
                    continue
                known_symbols = (
                    set(surface["functions"].keys())
                    | set(surface["classes"].keys())
                    | set(surface["constants"])
                )
                if sym_name not in known_symbols:
                    rel_py = resolved_py.relative_to(resolved_root).as_posix()
                    msg = (
                        f"MISSING_SYMBOL (line {lineno}): Symbol '{sym_name}' is not defined in `{rel_py}`."
                    )
                    if msg not in seen_findings:
                        seen_findings.add(msg)
                        findings.append(msg)

    # 2. CLI `--flag` invocations targeting existing closed-argparse Python scripts
    command_candidates: list[tuple[int, str]] = []
    for lineno, line in non_fenced:
        for span_match in INLINE_BACKTICK_RE.finditer(line):
            command_candidates.append((lineno, span_match.group(1)))
    command_candidates.extend(_extract_fenced_shell_commands(text))

    py_cmd_re = re.compile(
        r"(?:^|\bpython3?\s+)((?:<[A-Za-z0-9_.-]+>/)?[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.py)\b(.*)$"
    )
    for lineno, raw_cmd in command_candidates:
        for segment in re.split(r"\s*(?:&&|\|\||;|\|)\s*", raw_cmd):
            seg = segment.strip()
            if not seg:
                continue
            cmd_match = py_cmd_re.search(seg)
            if not cmd_match:
                continue
            raw_script, trailing = cmd_match.group(1), cmd_match.group(2)
            resolved_py = _resolve_repo_py_script(raw_script, doc_path, repo_root)
            if resolved_py is None:
                continue
            rel_py = resolved_py.relative_to(resolved_root).as_posix()
            if is_ignored_path(rel_py, active_ignores):
                continue
            surface = extract_python_ast_surface(resolved_py)
            if not surface["closed_argparse"]:
                continue
            # Strip quoted argument literals so flags inside quoted strings (e.g. --summary "--foo") are ignored
            unquoted = re.sub(r'"[^"]*"|\'[^\']*\'', ' "" ', trailing)
            unquoted = unquoted.split(" -- ", 1)[0]
            allowed_flags = set(surface["cli_flags"])
            for flag_match in CLI_LONG_FLAG_RE.finditer(unquoted):
                flag_tok = flag_match.group(1)
                if flag_tok not in allowed_flags:
                    msg = (
                        f"UNKNOWN_CLI_FLAG (line {lineno}): CLI flag '{flag_tok}' is not defined "
                        f"in argparse of `{rel_py}`."
                    )
                    if msg not in seen_findings:
                        seen_findings.add(msg)
                        findings.append(msg)

    return findings


_PYTHON_BUILTINS = set(dir(builtins))
_PYTHON_MODULE_DUNDERS = {
    "__name__",
    "__file__",
    "__doc__",
    "__package__",
    "__spec__",
    "__loader__",
    "__cached__",
    "__annotations__",
    "__builtins__",
    "__all__",
    "__debug__",
    "__class__",
}


def _collect_pattern_names(node: ast.AST, out: set[str]) -> None:
    """Collect bound target names from assignment, loop, with, or match patterns."""
    if isinstance(node, ast.Name):
        out.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            _collect_pattern_names(elt, out)
    elif isinstance(node, ast.Starred):
        _collect_pattern_names(node.value, out)
    elif hasattr(ast, "MatchAs") and isinstance(node, ast.MatchAs):
        if node.name:
            out.add(node.name)
        if node.pattern is not None:
            _collect_pattern_names(node.pattern, out)
    elif hasattr(ast, "MatchOr") and isinstance(node, ast.MatchOr):
        for pat in node.patterns:
            _collect_pattern_names(pat, out)
    elif hasattr(ast, "MatchSequence") and isinstance(node, ast.MatchSequence):
        for pat in node.patterns:
            _collect_pattern_names(pat, out)
    elif hasattr(ast, "MatchMapping") and isinstance(node, ast.MatchMapping):
        for pat in node.patterns:
            _collect_pattern_names(pat, out)
        if node.rest:
            out.add(node.rest)
    elif hasattr(ast, "MatchClass") and isinstance(node, ast.MatchClass):
        for pat in node.patterns:
            _collect_pattern_names(pat, out)
        for pat in node.kwd_patterns:
            _collect_pattern_names(pat, out)
    elif hasattr(ast, "MatchStar") and isinstance(node, ast.MatchStar):
        if node.name:
            out.add(node.name)


def _is_constant_bool(expr: ast.AST) -> bool | None:
    if isinstance(expr, ast.Constant) and isinstance(expr.value, (bool, int, type(None))):
        return bool(expr.value)
    return None


def _precollect_scope_bindings(stmts: list[ast.stmt], out: set[str], globals_: set[str], nonlocals: set[str]) -> None:
    """Pre-collect bindings in a module/class/function scope without crossing into nested scopes."""
    for stmt in stmts:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            out.add(stmt.name)
        elif isinstance(stmt, ast.Import):
            for alias in stmt.names:
                out.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(stmt, ast.ImportFrom):
            for alias in stmt.names:
                if alias.name != "*":
                    out.add(alias.asname or alias.name)
        elif isinstance(stmt, ast.Assign):
            for tgt in stmt.targets:
                _collect_pattern_names(tgt, out)
        elif isinstance(stmt, ast.AugAssign):
            _collect_pattern_names(stmt.target, out)
        elif isinstance(stmt, ast.AnnAssign):
            _collect_pattern_names(stmt.target, out)
        elif isinstance(stmt, (ast.For, ast.AsyncFor)):
            _collect_pattern_names(stmt.target, out)
            _precollect_scope_bindings(stmt.body, out, globals_, nonlocals)
            _precollect_scope_bindings(stmt.orelse, out, globals_, nonlocals)
        elif isinstance(stmt, ast.While):
            _precollect_scope_bindings(stmt.body, out, globals_, nonlocals)
            _precollect_scope_bindings(stmt.orelse, out, globals_, nonlocals)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            for item in stmt.items:
                if item.optional_vars is not None:
                    _collect_pattern_names(item.optional_vars, out)
            _precollect_scope_bindings(stmt.body, out, globals_, nonlocals)
        elif isinstance(stmt, ast.If):
            c_val = _is_constant_bool(stmt.test)
            if c_val is not False:
                _precollect_scope_bindings(stmt.body, out, globals_, nonlocals)
            if c_val is not True:
                _precollect_scope_bindings(stmt.orelse, out, globals_, nonlocals)
        elif isinstance(stmt, ast.Try) or (hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)):
            _precollect_scope_bindings(stmt.body, out, globals_, nonlocals)
            for handler in stmt.handlers:
                # ExceptHandler.name is scoped strictly to handler.body in Python 3,
                # but assignments inside handler.body bind in the enclosing scope.
                _precollect_scope_bindings(handler.body, out, globals_, nonlocals)
            _precollect_scope_bindings(stmt.orelse, out, globals_, nonlocals)
            _precollect_scope_bindings(stmt.finalbody, out, globals_, nonlocals)
        elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
            for case in stmt.cases:
                _collect_pattern_names(case.pattern, out)
                _precollect_scope_bindings(case.body, out, globals_, nonlocals)
        elif isinstance(stmt, ast.Global):
            globals_.update(stmt.names)
        elif isinstance(stmt, ast.Nonlocal):
            nonlocals.update(stmt.names)


def _collect_walrus_names(node: ast.AST, out: set[str]) -> None:
    """Collect NamedExpr (:=) targets within the current non-comprehension scope."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(child, ast.NamedExpr):
            out.add(child.target.id)
        _collect_walrus_names(child, out)


def check_python_lexical_scope(py_path: Path) -> list[dict[str, Any]]:
    """Walk Python AST lexical scopes and return unbound Load() name findings."""
    try:
        source = py_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(py_path))
    except (OSError, SyntaxError):
        return []

    future_annotations = False
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module == "__future__" and any(a.name == "annotations" for a in node.names):
                future_annotations = True
            if any(a.name == "*" for a in node.names):
                return []

    findings: list[dict[str, Any]] = []
    seen_unbound: set[tuple[int, str]] = set()

    # Scope entries: (kind, bound_names) where kind in {"module", "class", "function", "comprehension"}
    scopes: list[tuple[str, set[str]]] = []

    def is_bound(name: str) -> bool:
        if name in _PYTHON_BUILTINS or name in _PYTHON_MODULE_DUNDERS:
            return True
        for idx in range(len(scopes) - 1, -1, -1):
            kind, bound = scopes[idx]
            # Python class bodies do not form an enclosing lexical scope for nested functions/lambdas/comprehensions.
            if kind == "class" and idx < len(scopes) - 1:
                continue
            if name in bound:
                return True
        return False

    def bind_in_nearest_non_comp(name: str) -> None:
        for idx in range(len(scopes) - 1, -1, -1):
            kind, bound = scopes[idx]
            if kind != "comprehension":
                bound.add(name)
                return

    def walk_expr(node: ast.AST) -> None:
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Load) and not is_bound(node.id):
                key = (node.lineno, node.id)
                if key not in seen_unbound:
                    seen_unbound.add(key)
                    findings.append({"line": node.lineno, "name": node.id})
            return
        if isinstance(node, ast.NamedExpr):
            walk_expr(node.value)
            bind_in_nearest_non_comp(node.target.id)
            return
        if isinstance(node, ast.Lambda):
            for d in node.args.defaults:
                walk_expr(d)
            for kd in node.args.kw_defaults:
                if kd is not None:
                    walk_expr(kd)
            param_names = _extract_arg_names(node.args)
            scopes.append(("function", param_names))
            walk_expr(node.body)
            scopes.pop()
            return
        if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            gens = node.generators
            if gens:
                walk_expr(gens[0].iter)
            comp_bound: set[str] = set()
            scopes.append(("comprehension", comp_bound))
            for idx, gen in enumerate(gens):
                if idx > 0:
                    walk_expr(gen.iter)
                _collect_pattern_names(gen.target, comp_bound)
                for cond in gen.ifs:
                    walk_expr(cond)
            if isinstance(node, ast.DictComp):
                walk_expr(node.key)
                walk_expr(node.value)
            else:
                walk_expr(node.elt)
            scopes.pop()
            return
        for child in ast.iter_child_nodes(node):
            walk_expr(child)

    def _extract_arg_names(args: ast.arguments) -> set[str]:
        names: set[str] = set()
        for a in list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs):
            names.add(a.arg)
        if args.vararg is not None:
            names.add(args.vararg.arg)
        if args.kwarg is not None:
            names.add(args.kwarg.arg)
        return names

    def _walk_annotations_if_live(args: ast.arguments, returns: ast.AST | None) -> None:
        if future_annotations:
            return
        for a in list(args.posonlyargs) + list(args.args) + list(args.kwonlyargs):
            if a.annotation is not None:
                walk_expr(a.annotation)
        if args.vararg is not None and args.vararg.annotation is not None:
            walk_expr(args.vararg.annotation)
        if args.kwarg is not None and args.kwarg.annotation is not None:
            walk_expr(args.kwarg.annotation)
        if returns is not None:
            walk_expr(returns)

    def walk_stmts(stmts: list[ast.stmt]) -> None:
        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for dec in stmt.decorator_list:
                    walk_expr(dec)
                for d in stmt.args.defaults:
                    walk_expr(d)
                for kd in stmt.args.kw_defaults:
                    if kd is not None:
                        walk_expr(kd)
                _walk_annotations_if_live(stmt.args, stmt.returns)
                fn_bound = _extract_arg_names(stmt.args)
                fn_globals: set[str] = set()
                fn_nonlocals: set[str] = set()
                _precollect_scope_bindings(stmt.body, fn_bound, fn_globals, fn_nonlocals)
                for s in stmt.body:
                    _collect_walrus_names(s, fn_bound)
                fn_bound.difference_update(fn_globals)
                fn_bound.difference_update(fn_nonlocals)
                scopes.append(("function", fn_bound))
                walk_stmts(stmt.body)
                scopes.pop()
            elif isinstance(stmt, ast.ClassDef):
                for dec in stmt.decorator_list:
                    walk_expr(dec)
                for base in stmt.bases:
                    walk_expr(base)
                for kw in stmt.keywords:
                    walk_expr(kw.value)
                cls_bound: set[str] = set()
                cls_globals: set[str] = set()
                cls_nonlocals: set[str] = set()
                _precollect_scope_bindings(stmt.body, cls_bound, cls_globals, cls_nonlocals)
                for s in stmt.body:
                    _collect_walrus_names(s, cls_bound)
                scopes.append(("class", cls_bound))
                walk_stmts(stmt.body)
                scopes.pop()
            elif isinstance(stmt, ast.If):
                walk_expr(stmt.test)
                c_val = _is_constant_bool(stmt.test)
                if c_val is not False:
                    walk_stmts(stmt.body)
                if c_val is not True:
                    walk_stmts(stmt.orelse)
            elif isinstance(stmt, (ast.For, ast.AsyncFor)):
                walk_expr(stmt.iter)
                walk_stmts(stmt.body)
                walk_stmts(stmt.orelse)
            elif isinstance(stmt, ast.While):
                walk_expr(stmt.test)
                walk_stmts(stmt.body)
                walk_stmts(stmt.orelse)
            elif isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    walk_expr(item.context_expr)
                walk_stmts(stmt.body)
            elif isinstance(stmt, ast.Try) or (hasattr(ast, "TryStar") and isinstance(stmt, ast.TryStar)):
                walk_stmts(stmt.body)
                for handler in stmt.handlers:
                    if handler.type is not None:
                        walk_expr(handler.type)
                    if handler.name:
                        scopes.append(("function", {handler.name}))
                        walk_stmts(handler.body)
                        scopes.pop()
                    else:
                        walk_stmts(handler.body)
                walk_stmts(stmt.orelse)
                walk_stmts(stmt.finalbody)
            elif hasattr(ast, "Match") and isinstance(stmt, ast.Match):
                walk_expr(stmt.subject)
                for case in stmt.cases:
                    if case.guard is not None:
                        walk_expr(case.guard)
                    walk_stmts(case.body)
            elif isinstance(stmt, ast.AnnAssign):
                if not future_annotations:
                    walk_expr(stmt.annotation)
                if stmt.value is not None:
                    walk_expr(stmt.value)
            elif isinstance(stmt, ast.Assign):
                walk_expr(stmt.value)
                for tgt in stmt.targets:
                    if isinstance(tgt, (ast.Attribute, ast.Subscript)):
                        walk_expr(tgt.value)
                        if isinstance(tgt, ast.Subscript):
                            walk_expr(tgt.slice)
            elif isinstance(stmt, ast.AugAssign):
                if isinstance(stmt.target, (ast.Attribute, ast.Subscript)):
                    walk_expr(stmt.target.value)
                    if isinstance(stmt.target, ast.Subscript):
                        walk_expr(stmt.target.slice)
                elif isinstance(stmt.target, ast.Name) and not is_bound(stmt.target.id):
                    key = (stmt.lineno, stmt.target.id)
                    if key not in seen_unbound:
                        seen_unbound.add(key)
                        findings.append({"line": stmt.lineno, "name": stmt.target.id})
                walk_expr(stmt.value)
            elif isinstance(stmt, ast.Delete):
                for tgt in stmt.targets:
                    if isinstance(tgt, (ast.Attribute, ast.Subscript)):
                        walk_expr(tgt)
            elif isinstance(stmt, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal, ast.Pass, ast.Break, ast.Continue)):
                continue
            else:
                for child in ast.iter_child_nodes(stmt):
                    walk_expr(child)

    mod_bound: set[str] = set()
    mod_globals: set[str] = set()
    mod_nonlocals: set[str] = set()
    _precollect_scope_bindings(tree.body, mod_bound, mod_globals, mod_nonlocals)
    for s in tree.body:
        _collect_walrus_names(s, mod_bound)
    scopes.append(("module", mod_bound))
    walk_stmts(tree.body)
    scopes.pop()
    return findings


def _audit_gcloud_args_flags(
    text: str,
    non_fenced: list[tuple[int, str]],
) -> list[str]:
    """Flag repeated standalone --flag tokens inside `gcloud ... --args` strings."""
    findings: list[str] = []
    seen: set[tuple[int, str]] = set()
    candidates: list[tuple[int, str]] = []
    for lineno, line in non_fenced:
        for span_match in INLINE_BACKTICK_RE.finditer(line):
            candidates.append((lineno, span_match.group(1)))
    candidates.extend(_extract_fenced_shell_commands(text))

    gcloud_re = re.compile(r"\bgcloud\b")
    args_val_re = re.compile(r'--args(?:\s*=|\s+)(?:"([^"]*)"|\'([^\']*)\'|([^\s\\]+))')
    standalone_flag_re = re.compile(r"^(--[A-Za-z0-9][A-Za-z0-9_-]*)$")

    for lineno, cmd in candidates:
        if not gcloud_re.search(cmd):
            continue
        for am in args_val_re.finditer(cmd):
            raw_val = am.group(1) if am.group(1) is not None else (am.group(2) if am.group(2) is not None else (am.group(3) or ""))
            tokens = [t.strip() for t in re.split(r"[,\s]+", raw_val) if t.strip()]
            counts: dict[str, int] = {}
            for tok in tokens:
                fm = standalone_flag_re.match(tok)
                if fm:
                    fl = fm.group(1)
                    counts[fl] = counts.get(fl, 0) + 1
            for fl, cnt in sorted(counts.items()):
                if cnt >= 2 and (lineno, fl) not in seen:
                    seen.add((lineno, fl))
                    findings.append(
                        f"DUPLICATE_GCLOUD_ARGS_FLAG (line {lineno}): Repeated standalone flag '{fl}' "
                        f"in gcloud --args ({cnt}x); use '{fl}=val' syntax."
                    )
    return findings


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


def _strip_yaml_scalar(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
        return val[1:-1]
    return val


def _parse_yaml_flow_list(raw: str) -> list[str]:
    inner = raw.strip()
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1].strip()
    if not inner:
        return []
    return [_strip_yaml_scalar(part) for part in next(csv.reader([inner], skipinitialspace=True)) if part.strip()]


def _normalize_stale_pattern_item(raw: Any) -> dict[str, Any] | None:
    if isinstance(raw, dict):
        pat = str(raw.get("pattern") or "")
        if not pat:
            return None
        exempt = [str(x) for x in (raw.get("scope_exempt") or []) if str(x).strip()]
        return {"pattern": pat, "scope_exempt": exempt}
    pat = str(raw)
    return {"pattern": pat, "scope_exempt": []} if pat else None


def _load_sibling_manifest(
    repo_root: Path,
    manifest_path: Path | None = None,
) -> tuple[Path | None, list[dict[str, Any]], list[str]]:
    """Load .tripsitter_siblings.yml/.json using Python stdlib only."""
    errors: list[str] = []
    target: Path | None = manifest_path
    if target is None:
        for candidate_name in (".tripsitter_siblings.yml", ".tripsitter_siblings.json"):
            cand = repo_root / candidate_name
            if cand.is_file():
                target = cand
                break
    if target is None or not target.is_file():
        return None, [], errors

    raw_text = target.read_text(encoding="utf-8", errors="replace")
    if target.suffix.lower() == ".json" or raw_text.lstrip().startswith("{"):
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            return target, [], [f"SIBLING_MANIFEST_ERROR: Invalid JSON in `{target.name}`: {exc}"]
        raw_groups = data.get("groups") if isinstance(data, dict) else []
        if not isinstance(raw_groups, list):
            return target, [], [f"SIBLING_MANIFEST_ERROR: `groups` must be a list in `{target.name}`."]
        groups: list[dict[str, Any]] = []
        for g in raw_groups:
            if isinstance(g, dict):
                norm_pats = [
                    item
                    for item in (_normalize_stale_pattern_item(x) for x in (g.get("forbidden_stale_patterns") or []))
                    if item is not None
                ]
                groups.append(
                    {
                        "name": str(g.get("name") or "unnamed"),
                        "files": [str(x) for x in (g.get("files") or []) if str(x).strip()],
                        "forbidden_stale_patterns": norm_pats,
                    }
                )
        return target, groups, errors

    # Simple stdlib YAML subset parser for `groups: [{name, files, forbidden_stale_patterns}]`
    # and optional `sibling_groups:` + top-level `forbidden_stale_patterns:`.
    groups = []
    top_patterns: list[dict[str, Any]] = []
    sibling_group_list: list[dict[str, Any]] = []
    section = ""
    current_group: dict[str, Any] | None = None
    active_list_key: str | None = None
    active_pat_item: dict[str, Any] | None = None
    in_scope_exempt = False
    for raw_line in raw_text.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip())
        stripped = raw_line.strip()
        if indent == 0 and stripped.endswith(":") and not stripped.startswith("- "):
            section = stripped[:-1].strip()
            current_group = None
            active_list_key = None
            active_pat_item = None
            in_scope_exempt = False
            continue
        if section == "groups":
            if stripped.startswith("- "):
                item_rest = stripped[2:].strip()
                if item_rest.startswith("{") and item_rest.endswith("}"):
                    try:
                        flow_obj = json.loads(item_rest)
                        if isinstance(flow_obj, dict):
                            norm_pats = [
                                item
                                for item in (
                                    _normalize_stale_pattern_item(x)
                                    for x in (flow_obj.get("forbidden_stale_patterns") or [])
                                )
                                if item is not None
                            ]
                            groups.append(
                                {
                                    "name": str(flow_obj.get("name") or "unnamed"),
                                    "files": [str(x) for x in (flow_obj.get("files") or []) if str(x).strip()],
                                    "forbidden_stale_patterns": norm_pats,
                                }
                            )
                        continue
                    except json.JSONDecodeError:
                        pass
                if ":" in item_rest and (indent <= 2 or active_list_key is None):
                    current_group = {"name": "unnamed", "files": [], "forbidden_stale_patterns": []}
                    groups.append(current_group)
                    active_list_key = None
                    active_pat_item = None
                    in_scope_exempt = False
                    k, v = item_rest.split(":", 1)
                    k, v = k.strip(), v.strip()
                    if k == "name":
                        current_group["name"] = _strip_yaml_scalar(v)
                    elif k in ("files", "forbidden_stale_patterns"):
                        if v.startswith("["):
                            vals = _parse_yaml_flow_list(v)
                            current_group[k] = (
                                [{"pattern": x, "scope_exempt": []} for x in vals]
                                if k == "forbidden_stale_patterns"
                                else vals
                            )
                        elif not v:
                            active_list_key = k
                        else:
                            val = _strip_yaml_scalar(v)
                            current_group[k] = (
                                [{"pattern": val, "scope_exempt": []}]
                                if k == "forbidden_stale_patterns"
                                else [val]
                            )
                    continue
                if current_group is not None and active_list_key is not None:
                    if active_list_key == "files":
                        current_group["files"].append(_strip_yaml_scalar(item_rest))
                    elif active_list_key == "forbidden_stale_patterns":
                        if in_scope_exempt and active_pat_item is not None and ":" not in item_rest:
                            active_pat_item["scope_exempt"].append(_strip_yaml_scalar(item_rest))
                        elif item_rest.startswith("pattern:"):
                            in_scope_exempt = False
                            active_pat_item = {
                                "pattern": _strip_yaml_scalar(item_rest.split(":", 1)[1]),
                                "scope_exempt": [],
                            }
                            current_group["forbidden_stale_patterns"].append(active_pat_item)
                        else:
                            in_scope_exempt = False
                            active_pat_item = {"pattern": _strip_yaml_scalar(item_rest), "scope_exempt": []}
                            current_group["forbidden_stale_patterns"].append(active_pat_item)
                    continue
            if current_group is not None and ":" in stripped:
                k, v = stripped.split(":", 1)
                k, v = k.strip(), v.strip()
                if k == "name":
                    current_group["name"] = _strip_yaml_scalar(v)
                    active_list_key = None
                    in_scope_exempt = False
                elif k in ("files", "forbidden_stale_patterns"):
                    in_scope_exempt = False
                    active_pat_item = None
                    if v.startswith("["):
                        vals = _parse_yaml_flow_list(v)
                        current_group[k] = (
                            [{"pattern": x, "scope_exempt": []} for x in vals]
                            if k == "forbidden_stale_patterns"
                            else vals
                        )
                        active_list_key = None
                    elif not v:
                        active_list_key = k
                    else:
                        val = _strip_yaml_scalar(v)
                        current_group[k] = (
                            [{"pattern": val, "scope_exempt": []}]
                            if k == "forbidden_stale_patterns"
                            else [val]
                        )
                        active_list_key = None
                elif k == "scope_exempt" and active_pat_item is not None:
                    if v.startswith("["):
                        active_pat_item["scope_exempt"].extend(_parse_yaml_flow_list(v))
                        in_scope_exempt = False
                    elif not v:
                        in_scope_exempt = True
                    else:
                        active_pat_item["scope_exempt"].append(_strip_yaml_scalar(v))
                        in_scope_exempt = False
        elif section == "sibling_groups":
            if indent == 2 and stripped.endswith(":") and not stripped.startswith("- "):
                current_group = {"name": stripped[:-1].strip(), "files": [], "forbidden_stale_patterns": []}
                sibling_group_list.append(current_group)
                active_list_key = None
            elif current_group is not None:
                if stripped.startswith("- ") and active_list_key == "files":
                    current_group["files"].append(_strip_yaml_scalar(stripped[2:]))
                elif stripped.startswith("files:"):
                    v = stripped.split(":", 1)[1].strip()
                    if v.startswith("["):
                        current_group["files"] = _parse_yaml_flow_list(v)
                        active_list_key = None
                    else:
                        active_list_key = "files"
                elif ":" in stripped and not stripped.startswith("- "):
                    active_list_key = None
        elif section == "forbidden_stale_patterns":
            if stripped.startswith("- "):
                rest = stripped[2:].strip()
                if in_scope_exempt and active_pat_item is not None and indent >= 4 and ":" not in rest:
                    active_pat_item["scope_exempt"].append(_strip_yaml_scalar(rest))
                elif rest.startswith("pattern:"):
                    in_scope_exempt = False
                    active_pat_item = {
                        "pattern": _strip_yaml_scalar(rest.split(":", 1)[1]),
                        "scope_exempt": [],
                    }
                    top_patterns.append(active_pat_item)
                elif ":" not in rest:
                    in_scope_exempt = False
                    active_pat_item = {"pattern": _strip_yaml_scalar(rest), "scope_exempt": []}
                    top_patterns.append(active_pat_item)
            elif stripped.startswith("pattern:"):
                in_scope_exempt = False
                active_pat_item = {
                    "pattern": _strip_yaml_scalar(stripped.split(":", 1)[1]),
                    "scope_exempt": [],
                }
                top_patterns.append(active_pat_item)
            elif stripped.startswith("scope_exempt:") and active_pat_item is not None:
                v = stripped.split(":", 1)[1].strip()
                if v.startswith("["):
                    active_pat_item["scope_exempt"].extend(_parse_yaml_flow_list(v))
                    in_scope_exempt = False
                elif not v:
                    in_scope_exempt = True
                else:
                    active_pat_item["scope_exempt"].append(_strip_yaml_scalar(v))
                    in_scope_exempt = False

    if sibling_group_list and not groups:
        for sg in sibling_group_list:
            sg["forbidden_stale_patterns"] = [dict(p) for p in top_patterns]
            groups.append(sg)
    return target, groups, errors


def _audit_sibling_manifest(
    rel_doc: str,
    repo_root: Path,
    manifest_path: Path | None = None,
) -> tuple[list[str], bool]:
    """Check sibling groups for forbidden_stale_patterns and return (findings, has_sibling_changes)."""
    _, groups, load_errors = _load_sibling_manifest(repo_root, manifest_path)
    findings = list(load_errors)
    has_sibling_changes = False
    for grp in groups:
        grp_files = grp.get("files") or []
        if rel_doc not in grp_files:
            continue
        patterns = grp.get("forbidden_stale_patterns") or []
        for sib_rel in grp_files:
            if sib_rel == rel_doc:
                continue
            sib_path = repo_root / sib_rel
            if not sib_path.is_file():
                continue
            sib_text = sib_path.read_text(encoding="utf-8", errors="replace")
            for pat_entry in patterns:
                if isinstance(pat_entry, dict):
                    pat = str(pat_entry.get("pattern") or "")
                    exempt = set(pat_entry.get("scope_exempt") or [])
                else:
                    pat = str(pat_entry)
                    exempt = set()
                if not pat or sib_rel in exempt:
                    continue
                try:
                    rx = re.compile(pat)
                except re.error:
                    rx = re.compile(re.escape(pat))
                for lineno, line in enumerate(sib_text.splitlines(), start=1):
                    if rx.search(line):
                        has_sibling_changes = True
                        findings.append(
                            f"STALE_SIBLING_CLAIM (group '{grp['name']}', file '{sib_rel}', line {lineno}): "
                            f"Matches forbidden stale pattern '{pat}'."
                        )
                        break
    return findings, has_sibling_changes


def _count_sentence_words_findings(
    non_fenced: list[tuple[int, str]],
    max_sentence_words: int,
) -> list[str]:
    """Check prose sentence lengths, counting backtick code spans as 1 word."""
    if max_sentence_words <= 0:
        return []
    findings: list[str] = []
    para_lines: list[tuple[int, str]] = []

    def check_buf() -> None:
        if not para_lines:
            return
        start_ln = para_lines[0][0]
        joined = " ".join(ln_txt for _, ln_txt in para_lines)
        joined = re.sub(r"`[^`]+`", "CODE_SPAN", joined)
        joined = re.sub(r"!?\[([^\]]*)\]\([^)]+\)", r"\1", joined)
        for abbr in ("e.g.", "i.e.", "U.S.", "U.K.", "vs.", "etc.", "No.", "Dr.", "Mr.", "Ms.", "Fig.", "Sec."):
            joined = joined.replace(abbr, abbr.replace(".", "_DOT_"))
        joined = re.sub(r"(\d)\.(\d)", r"\1_DOT_\2", joined)
        joined = re.sub(r"\b([A-Za-z])\.([A-Za-z])\.", r"\1_DOT_\2_DOT_", joined)
        for sent in re.split(r"(?<=[.!?])\s+", joined):
            words = [w for w in sent.split() if w]
            if len(words) > max_sentence_words:
                findings.append(
                    f"LONG_SENTENCE (line {start_ln}): Sentence has {len(words)} words "
                    f"(cap: {max_sentence_words}). Split into concise statements."
                )

    for lineno, line in non_fenced:
        stripped = line.strip()
        is_non_prose = (
            not stripped
            or stripped.startswith(("#", "|", "-", "*", ">", "---"))
            or re.match(r"^\d+\.\s", stripped) is not None
        )
        if is_non_prose:
            check_buf()
            para_lines = []
        else:
            para_lines.append((lineno, stripped))
    check_buf()
    return findings


def _expand_glossary_term_variants(raw_term: str) -> set[str]:
    """Normalize slash pairs, parenthetical aliases, ranges (SK-1..SK-4), and multi-word tags."""
    t = raw_term.strip()
    variants: set[str] = set()
    paren_matches = re.findall(r"\(([^)]+)\)", t)
    base = re.sub(r"\([^)]*\)", "", t).strip()
    parts = [p.strip().strip("`") for p in re.split(r"\s*[/,]\s*", base) if p.strip()]
    for part in parts:
        variants.add(part)
    for pm in paren_matches:
        pm_clean = pm.strip().strip("`[]<>")
        if pm_clean:
            variants.add(pm_clean)

    expanded: set[str] = set()
    for v in variants:
        expanded.add(v)
        rm = re.match(r"^(.*?)(\d+)\s*\.\.\s*(?:\1)?(\d+)$", v)
        if rm:
            prefix, s_str, e_str = rm.group(1), rm.group(2), rm.group(3)
            s_i, e_i = int(s_str), int(e_str)
            width = len(s_str)
            if 0 <= e_i - s_i <= 200:
                for num in range(s_i, e_i + 1):
                    expanded.add(f"{prefix}{num:0{width}d}")
    return {v for v in expanded if v}


def _parse_glossary_tables(
    sections: list[dict[str, Any]],
    glossary_heading_regex: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Parse 2-col and 4-col glossary tables in sections matching `glossary_heading_regex`."""
    try:
        heading_rx = re.compile(glossary_heading_regex)
    except re.error as exc:
        return [], [], [f"GLOSSARY_REGEX_ERROR: Invalid --glossary-heading-regex: {exc}"]

    glossary_secs = [s for s in sections if heading_rx.search(s["heading"])]
    entries: list[dict[str, Any]] = []
    for gs in glossary_secs:
        in_table = False
        header_seen = False
        is_dual_pair_4col = False
        for rel_idx, ln in enumerate(gs["content"].splitlines()):
            st = ln.strip()
            if st.startswith("|") and "|" in st[1:]:
                if all(c in "|-: " for c in st):
                    continue
                if not in_table or not header_seen:
                    in_table = True
                    header_seen = True
                    header_cells = [c.strip().strip("`").lower() for c in st.strip("|").split("|")]
                    is_dual_pair_4col = (
                        len(header_cells) >= 4
                        and any(k in header_cells[2] for k in ("acronym", "term", "code", "symbol", "identifier"))
                        and not any(k in header_cells[2] for k in ("scope", "domain", "role", "category"))
                    )
                    continue
                cells = [c.strip() for c in st.strip("|").split("|")]
                pairs: list[tuple[str, str]] = []
                if len(cells) >= 4 and is_dual_pair_4col:
                    if cells[0]:
                        pairs.append((cells[0], cells[1]))
                    if cells[2]:
                        pairs.append((cells[2], cells[3]))
                elif len(cells) >= 2 and cells[0]:
                    pairs.append((cells[0], " ".join(c for c in cells[1:] if c)))
                for term_cell, def_cell in pairs:
                    variants = _expand_glossary_term_variants(term_cell)
                    entries.append(
                        {
                            "raw": term_cell,
                            "variants": variants,
                            "definition": def_cell,
                            "line": gs["start_line"] + rel_idx,
                        }
                    )
            else:
                in_table = False
                header_seen = False
    return glossary_secs, entries, []


def _audit_glossary(
    text: str,
    glossary_heading_regex: str,
) -> list[str]:
    """Verify bidirectional glossary coverage and first-use acronym expansion order."""
    sections = parse_markdown_sections(text)
    glossary_secs, entries, parse_errors = _parse_glossary_tables(sections, glossary_heading_regex)
    if parse_errors:
        return parse_errors

    findings: list[str] = []
    glossary_sec_idxs = {s["index"] for s in glossary_secs}
    body_sections = [s for s in sections if s["index"] not in glossary_sec_idxs]
    body_text = "\n".join(s["content"] for s in body_sections) if body_sections else text

    # Build searchable text of other glossary definitions so cross-referenced terms count as used
    all_defs = [e["definition"] for e in entries]
    glossary_variants_all: set[str] = set()
    for idx, entry in enumerate(entries):
        glossary_variants_all.update(entry["variants"])
        other_defs = "\n".join(d for j, d in enumerate(all_defs) if j != idx)
        search_corpus = body_text + "\n" + other_defs
        used = False
        for v in entry["variants"]:
            if v.endswith("*"):
                pat = r"(?<![A-Za-z0-9])" + re.escape(v[:-1]) + r"[A-Za-z0-9_.-]*"
            elif v.startswith("*"):
                pat = r"[A-Za-z0-9_.-]*" + re.escape(v[1:]) + r"(?![A-Za-z0-9])"
            else:
                pat = r"(?<![A-Za-z0-9])" + re.escape(v) + r"(?![A-Za-z0-9])"
            if re.search(pat, search_corpus):
                used = True
                break
        if not used:
            findings.append(
                f"UNUSED_GLOSSARY_TERM (line {entry['line']}): Glossary term {entry['raw']} is not referenced in the document."
            )

    # Check body prose (outside fenced code blocks and inline code) for missing / out-of-order / unexpanded acronyms
    non_fenced_body = strip_fenced_code_blocks(body_text)
    prose_lines: list[tuple[int, str]] = []
    for _, line in non_fenced_body:
        # Preserve (`ACRONYM`) expansions before stripping inline code spans
        normalized = re.sub(r"\(\s*`([A-Z][A-Z0-9-]{1,12})`\s*\)", r"(\1)", line)
        clean = strip_inline_code(normalized)
        # Strip URLs and domain names like SAM.gov
        clean = re.sub(r"https?://\S+", " ", clean)
        clean = re.sub(r"\b[A-Za-z0-9_-]+\.(?:gov|org|com|io|net|edu|py|md|json|yml|yaml|csv|parquet)\b", " ", clean)
        prose_lines.append((_, clean))
    prose_joined = "\n".join(l for _, l in prose_lines)

    # Map each acronym to its first Full Phrase (ACRONYM) expansion offset
    expansion_re = re.compile(
        r"([A-Za-z][A-Za-z0-9'-]*(?:\s+[A-Za-z][A-Za-z0-9'-]*){1,8})\s*\(\s*([A-Z][A-Z0-9-]{1,12})(?:\s*,[^)]*)?\s*\)"
    )
    first_expansion_pos: dict[str, tuple[int, int]] = {}
    for m in expansion_re.finditer(prose_joined):
        tok = m.group(2)
        if tok not in first_expansion_pos:
            first_expansion_pos[tok] = (m.start(1), m.start(2))

    has_glossary = len(entries) > 0
    seen_missing: set[str] = set()
    seen_order: set[str] = set()

    for m in ACRONYM_TOKEN_RE.finditer(prose_joined):
        tok = m.group(1)
        pos = m.start()
        # Skip hyphen-bounded sub-tokens (e.g. GEX inside COMM-04-GEX)
        if pos > 0 and prose_joined[pos - 1] == "-":
            continue
        if m.end() < len(prose_joined) and prose_joined[m.end()] == "-":
            continue
        if tok in COMMON_ACRONYMS:
            continue

        # Check out-of-order expansion
        if tok in first_expansion_pos:
            _, exp_paren_pos = first_expansion_pos[tok]
            if pos < exp_paren_pos:
                if tok not in seen_order:
                    seen_order.add(tok)
                    findings.append(
                        f"OUT_OF_ORDER_ACRONYM: Acronym '{tok}' appears in prose before its `Full Phrase ({tok})` expansion."
                    )
                continue

        in_glossary = (
            tok in glossary_variants_all
            or any((v.endswith("*") and tok.startswith(v[:-1])) for v in glossary_variants_all)
            or any(tok in v.split() for v in glossary_variants_all)
        )
        if not in_glossary and tok not in first_expansion_pos and tok not in seen_missing:
            seen_missing.add(tok)
            if has_glossary:
                findings.append(
                    f"MISSING_GLOSSARY_TERM: Acronym '{tok}' is used in prose but missing from the glossary table."
                )
            else:
                findings.append(
                    f"UNEXPANDED_FIRST_ACRONYM: Acronym '{tok}' is used in prose without `Full Phrase ({tok})` expansion."
                )

    return findings


def _collect_referenced_python_files(
    text: str,
    non_fenced: list[tuple[int, str]],
    doc_path: Path,
    repo_root: Path,
    active_ignores: list[str],
) -> list[Path]:
    """Collect unique existing repo .py files referenced by the doc or modified in git diff."""
    resolved_root = repo_root.resolve()
    candidates: dict[str, Path] = {}

    py_ref_re = re.compile(
        r"(?<![A-Za-z0-9_./:-])([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.py)(?![A-Za-z0-9_.-])"
    )
    for _, line in non_fenced:
        for span_match in INLINE_BACKTICK_RE.finditer(line):
            span = span_match.group(1)
            for match in py_ref_re.finditer(span):
                rel_cand = match.group(1)
                if is_ignored_path(rel_cand, active_ignores):
                    continue
                resolved = _resolve_repo_py_script(rel_cand, doc_path, repo_root)
                if resolved is not None:
                    rel_key = resolved.relative_to(resolved_root).as_posix()
                    candidates[rel_key] = resolved

    for _, raw_cmd in _extract_fenced_shell_commands(text):
        for match in re.finditer(r"([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.py)\b", raw_cmd):
            rel_cand = match.group(1)
            if is_ignored_path(rel_cand, active_ignores):
                continue
            resolved = _resolve_repo_py_script(rel_cand, doc_path, repo_root)
            if resolved is not None:
                rel_key = resolved.relative_to(resolved_root).as_posix()
                candidates[rel_key] = resolved

    git_ctx = _inspect_git_diff_context(doc_path, repo_root)
    for changed_rel in git_ctx.get("changed_files") or []:
        if not changed_rel.endswith(".py") or is_ignored_path(changed_rel, active_ignores):
            continue
        p = (repo_root / changed_rel).resolve()
        if p.is_file() and p.is_relative_to(resolved_root):
            candidates[changed_rel] = p

    return [candidates[k] for k in sorted(candidates)]


def audit_document(
    doc_path: Path,
    repo_root: Path,
    max_paragraph_words: int = DEFAULT_MAX_PARAGRAPH_WORDS,
    ignore_globs: list[str] | None = None,
    *,
    check_glossary: bool = False,
    glossary_heading_regex: str = DEFAULT_GLOSSARY_HEADING_REGEX,
    max_sentence_words: int = 0,
    sibling_manifest_path: Path | None = None,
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

    # 2. Deterministic Python AST CLI flag & symbol verification (0 LLM tokens)
    findings.extend(_audit_ast_cli_and_symbols(text, non_fenced, doc_path, repo_root, active_ignores))
    findings.extend(_audit_gcloud_args_flags(text, non_fenced))

    # 3. Python AST lexical scope checker on referenced / git-diff .py files
    for py_file in _collect_referenced_python_files(text, non_fenced, doc_path, repo_root, active_ignores):
        try:
            rel_py = py_file.resolve().relative_to(resolved_repo_root).as_posix()
        except ValueError:
            rel_py = py_file.name
        for item in check_python_lexical_scope(py_file):
            findings.append(
                f"UNBOUND_PYTHON_NAME (line {item['line']}): Name '{item['name']}' in `{rel_py}` "
                "is not bound in enclosing scopes, builtins, or module dunders."
            )

    # 4. Sentence length & glossary checks (TS-1)
    if max_sentence_words > 0:
        findings.extend(_count_sentence_words_findings(non_fenced, max_sentence_words))
    if check_glossary:
        findings.extend(_audit_glossary(text, glossary_heading_regex))

    try:
        rel_doc_str = doc_path.resolve().relative_to(resolved_repo_root).as_posix()
    except ValueError:
        rel_doc_str = doc_path.name

    # 5. Sibling manifest stale-claim check (TS-3)
    sib_findings, sib_changed = _audit_sibling_manifest(rel_doc_str, repo_root, sibling_manifest_path)
    findings.extend(sib_findings)

    status = "KEY 1: GROUNDED / GO" if not findings else "KEY 1: HALLUCINATION RISK / NO-GO"
    return {
        "mode": "audit-doc",
        "status": status,
        "ok": len(findings) == 0,
        "doc_path": rel_doc_str,
        "doc_sha256": doc_hash,
        "has_sibling_changes": sib_changed,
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
    r"|cross-surface|mirror|downstream|commands/|skills/|agents/|wiki|manifest\w*|ci\s+workflow\w*"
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
    if runs_ledger_path is not None:
        ledger_file = runs_ledger_path
    else:
        env_ledger = (os.environ.get("TRIP_SITTER_RUNS_JSONL") or "").strip()
        if env_ledger:
            ep = Path(env_ledger)
            ledger_file = ep if ep.is_absolute() else (repo_root / ep)
        else:
            ledger_file = repo_root / ".tripsitter" / "runs.jsonl"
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


def _is_acronym_expanded(token: str, prefix_text: str) -> bool:
    """Check whether `Full Phrase (TOKEN)` with matching leading initials appears in `prefix_text`."""
    letters = [ch.upper() for ch in token if ch.isalpha()]
    if len(letters) < 2:
        return True
    pat = re.compile(
        r"([A-Za-z][A-Za-z0-9'-]*(?:\s+[A-Za-z][A-Za-z0-9'-]*){1,8})\s*\(\s*`?"
        + re.escape(token)
        + r"`?\s*\)"
    )
    stop_words = {"of", "the", "and", "in", "to", "for", "a", "an", "on", "by", "or", "with"}
    for m in pat.finditer(prefix_text):
        phrase = m.group(1)
        words = [w for p in re.split(r"[\s-]+", phrase) for w in [p.strip("`'\"")] if w]
        initials_all = [w[0].upper() for w in words if w[0].isalpha()]
        initials_filtered = [w[0].upper() for w in words if w.lower() not in stop_words and w[0].isalpha()]
        n = len(letters)
        if (len(initials_all) >= n and initials_all[-n:] == letters) or (
            len(initials_filtered) >= n and initials_filtered[-n:] == letters
        ):
            return True
    return False


def _collect_repo_surface_inventory(repo_root: Path) -> dict[str, Any]:
    """Build a zero-token inventory of paired manifests, skills, commands, agents, and CI workflows."""
    manifests = [
        rel
        for rel in (
            "plugin.json",
            "gemini-extension.json",
            ".agents/skills.json",
            ".agents/agents.json",
            "gemini-sync/sync_manifest.json",
        )
        if (repo_root / rel).is_file()
    ]
    skills_dir = repo_root / "skills"
    skills_count = (
        sum(1 for p in skills_dir.iterdir() if p.is_dir() and (p / "SKILL.md").is_file())
        if skills_dir.is_dir()
        else 0
    )
    cmds_dir = repo_root / "commands"
    commands_count = len(list(cmds_dir.glob("*.toml"))) if cmds_dir.is_dir() else 0
    agents_dir = repo_root / "agents"
    agents_count = len(list(agents_dir.glob("*.md"))) if agents_dir.is_dir() else 0
    wf_dir = repo_root / ".github" / "workflows"
    workflows = (
        sorted(p.name for p in wf_dir.iterdir() if p.suffix in (".yml", ".yaml"))
        if wf_dir.is_dir()
        else []
    )
    return {
        "manifests": manifests,
        "skills_count": skills_count,
        "commands_count": commands_count,
        "agents_count": agents_count,
        "workflows": workflows,
    }


def extract_typed_nodes(
    doc_path: Path,
    repo_root: Path,
    *,
    git_ctx: dict[str, Any] | None = None,
    standard_paths: list[Path] | None = None,
    ignore_globs: list[str] | None = None,
) -> dict[str, Any]:
    """Parse a Markdown spec and referenced repo files into tree-sitter-style typed category queues."""
    raw_text = doc_path.read_text(encoding="utf-8", errors="replace") if doc_path.is_file() else ""
    active_ignores = load_ignore_globs(repo_root, ignore_globs)
    resolved_root = repo_root.resolve()
    non_fenced = strip_fenced_code_blocks(raw_text)
    all_lines = raw_text.splitlines()
    git_info = git_ctx if git_ctx is not None else _inspect_git_diff_context(doc_path, repo_root)

    # 1. QUANT nodes: global equations/bounds, unit/currency scalars, and Markdown tables
    equations: list[dict[str, Any]] = []
    scalars: list[dict[str, Any]] = []
    tables: list[dict[str, Any]] = []

    in_table = False
    t_start = 0
    t_headers: list[str] = []
    t_rows = 0
    t_last_line = 0

    for lineno, line in non_fenced:
        stripped = line.strip()
        if stripped.startswith("|") and "|" in stripped[1:]:
            is_sep = all(c in "|-: " for c in stripped)
            cells = [c.strip() for c in stripped.strip("|").split("|")]
            if not in_table:
                in_table = True
                t_start = lineno
                t_headers = cells
                t_rows = 0
            elif not is_sep:
                t_rows += 1
            t_last_line = lineno
        else:
            if in_table:
                tables.append(
                    {
                        "start_line": t_start,
                        "end_line": t_last_line,
                        "cols": len(t_headers),
                        "rows": t_rows,
                        "headers": t_headers[:6],
                    }
                )
                in_table = False

        for eq_m in EQUATION_NODE_RE.finditer(line):
            expr = " ".join(eq_m.group(0).split())
            if len(expr) >= 3:
                equations.append({"line": lineno, "expr": expr[:80]})
        for sc_m in SCALAR_NODE_RE.finditer(line):
            scalars.append({"line": lineno, "value": " ".join(sc_m.group(0).split())})

    if in_table:
        tables.append(
            {
                "start_line": t_start,
                "end_line": t_last_line,
                "cols": len(t_headers),
                "rows": t_rows,
                "headers": t_headers[:6],
            }
        )

    # 2. PROOF nodes: referenced repo files + Python AST surfaces, CLI flags, storage/determinism claims
    referenced_paths: dict[str, int] = {}
    for lineno, line in non_fenced:
        for span_m in INLINE_BACKTICK_RE.finditer(line):
            for pm in EMBEDDED_PATH_RE.finditer(span_m.group(1)):
                cand = pm.group(1)
                if not cand.startswith(("http", "/", "..", "~")) and "<" not in cand and "*" not in cand:
                    referenced_paths.setdefault(cand, lineno)
        cleaned_no_code = strip_inline_code(line)
        for lm in MD_LINK_RE.finditer(cleaned_no_code):
            tgt = lm.group(1).strip().split("#", 1)[0]
            if tgt and not tgt.startswith(("http://", "https://", "mailto:")):
                resolved_l = (doc_path.parent / tgt).resolve()
                if resolved_l.is_file() and resolved_l.is_relative_to(resolved_root):
                    referenced_paths.setdefault(resolved_l.relative_to(resolved_root).as_posix(), lineno)

    for lineno, cmd_str in _extract_fenced_shell_commands(raw_text):
        for pm in EMBEDDED_PATH_RE.finditer(cmd_str):
            cand = pm.group(1)
            if not cand.startswith(("http", "/", "..", "~")) and "<" not in cand and "*" not in cand:
                referenced_paths.setdefault(cand, lineno)

    doc_identifiers = set(re.findall(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\b", raw_text))
    resolved_code_files: list[dict[str, Any]] = []
    known_script_flags: dict[str, set[str]] = {}
    for rel_cand, first_ln in sorted(referenced_paths.items(), key=lambda kv: kv[1]):
        if is_ignored_path(rel_cand, active_ignores):
            continue
        cand_path = repo_root / rel_cand
        if not cand_path.exists() and (doc_path.parent / rel_cand).exists():
            cand_path = (doc_path.parent / rel_cand).resolve()
        exists = cand_path.is_file()
        entry: dict[str, Any] = {"line": first_ln, "path": rel_cand, "exists": exists}
        if exists and cand_path.suffix == ".py":
            surf = extract_python_ast_surface(cand_path)
            if surf["parse_ok"]:
                matched_syms = []
                for fn_name, span in sorted(surf["functions"].items()):
                    if "." not in fn_name and fn_name in doc_identifiers:
                        matched_syms.append(f"{fn_name}@L{span[0]}-{span[1]}")
                for cls_name, span in sorted(surf["classes"].items()):
                    if cls_name in doc_identifiers:
                        matched_syms.append(f"{cls_name}@L{span[0]}-{span[1]}")
                entry["functions_count"] = len(surf["functions"])
                entry["classes_count"] = len(surf["classes"])
                entry["cli_flags"] = surf["cli_flags"]
                entry["matched_symbols"] = matched_syms[:12]
                if surf["closed_argparse"]:
                    known_script_flags[rel_cand] = set(surf["cli_flags"])
        resolved_code_files.append(entry)

    all_known_flags = set().union(*known_script_flags.values()) if known_script_flags else set()
    cli_flag_nodes: list[dict[str, Any]] = []
    seen_flags: set[tuple[int, str]] = set()
    for lineno, line in enumerate(all_lines, start=1):
        for fm in CLI_LONG_FLAG_RE.finditer(line):
            fl = fm.group(1)
            if (lineno, fl) in seen_flags:
                continue
            seen_flags.add((lineno, fl))
            status = "VERIFIED_AST" if fl in all_known_flags else "UNBOUND_OR_UNVERIFIED"
            cli_flag_nodes.append({"line": lineno, "flag": fl, "status": status})

    proof_claim_re = re.compile(
        r"\b(upsert|idempoten\w*|without\s+locking|overwrite\w*|in\s+place|summary\s+prompt|mental\s+math|backing\s+(?:query|script)|sha-?256|schema|primary\s+key)\b",
        re.IGNORECASE,
    )
    proof_claims: list[dict[str, Any]] = []
    for lineno, line in non_fenced:
        if proof_claim_re.search(line):
            proof_claims.append({"line": lineno, "snippet": " ".join(line.strip().split())[:110]})

    # 3. DOCS nodes: heading outline, acronym first-use expansion status, vague qualifiers, cadence/modal rules
    headings: list[dict[str, Any]] = []
    acronyms_seen: dict[str, dict[str, Any]] = {}
    vague_qualifiers: list[dict[str, Any]] = []
    normative_claims: list[dict[str, Any]] = []
    cadence_norm_re = re.compile(
        r"\b(every\s+\d+\s*(?:ms|s|sec|seconds|m|min|minutes|h|hours|d|days)|streaming\s+consumer|batch\s+runs?|continuously|must\s+not|never|strictly|prohibited)\b",
        re.IGNORECASE,
    )

    running_prefix_lines: list[str] = []
    for lineno, line in non_fenced:
        running_prefix_lines.append(line)
        stripped = line.strip()
        hm = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if hm:
            headings.append({"line": lineno, "level": len(hm.group(1)), "title": hm.group(2).strip()})

        prefix_joined = "\n".join(running_prefix_lines)
        for am in ACRONYM_TOKEN_RE.finditer(line):
            tok = am.group(1)
            if tok in COMMON_ACRONYMS or tok in acronyms_seen:
                continue
            if tok.isdigit() or len(tok) < 3:
                continue
            acronyms_seen[tok] = {
                "token": tok,
                "first_line": lineno,
                "expanded": _is_acronym_expanded(tok, prefix_joined),
            }

        fluff_hits = sorted({m.group(1).lower() for m in FLUFF_QUALIFIER_RE.finditer(line)})
        if fluff_hits:
            vague_qualifiers.append({"line": lineno, "terms": fluff_hits})

        if not hm and cadence_norm_re.search(line):
            normative_claims.append({"line": lineno, "snippet": " ".join(stripped.split())[:110]})

    # 4. OPS nodes: infra/deploy surfaces, auth/trust surfaces, concurrency/retries, rollback + negative-space flags
    infra_re = re.compile(
        r"\b(kubernetes|k8s|kafka|docker|container|cloud\s+run|cron|schedule\w*|github\s+actions|webhook|apps\s+script|worker\w*|cluster)\b",
        re.IGNORECASE,
    )
    auth_re = re.compile(
        r"\b(tenant_id|oauth|iam|auth\w*|token\w*|secret\w*|permission\w*|header\w*|\.gitignore|ssrf)\b",
        re.IGNORECASE,
    )
    lock_primitive_re = re.compile(
        r"\b(lockservice|fcntl|flock|advisory\s+lock|for\s+update|compare-and-swap|requiredrevisionid|mutex|distributed\s+lock)\b",
        re.IGNORECASE,
    )
    concurrency_re = re.compile(
        r"\b(without\s+locking|concurrent\w*|lock\w*|retr(?:y|ies)|timeout\w*|quota\w*|rate-limit\w*)\b",
        re.IGNORECASE,
    )
    rollback_re = re.compile(r"\b(rollback|kill-switch|revert|pause)\b", re.IGNORECASE)
    negated_rollback_re = re.compile(r"\bno\s+changes?\s+to\b.*\brollback\b", re.IGNORECASE)

    infra_surfaces: list[dict[str, Any]] = []
    auth_surfaces: list[dict[str, Any]] = []
    concurrency_claims: list[dict[str, Any]] = []
    rollback_claims: list[dict[str, Any]] = []
    has_lock_primitive = bool(lock_primitive_re.search(raw_text))
    has_actionable_rollback = False

    for lineno, line in non_fenced:
        stripped = " ".join(line.strip().split())
        inf_hits = sorted({m.group(1) for m in infra_re.finditer(line)})
        if inf_hits:
            infra_surfaces.append({"line": lineno, "terms": inf_hits})
        au_hits = sorted({m.group(1) for m in auth_re.finditer(line)})
        if au_hits:
            auth_surfaces.append({"line": lineno, "terms": au_hits})
        if concurrency_re.search(line):
            concurrency_claims.append({"line": lineno, "snippet": stripped[:110]})
        if rollback_re.search(line):
            rollback_claims.append({"line": lineno, "snippet": stripped[:110]})
            if not negated_rollback_re.search(line):
                has_actionable_rollback = True

    # 5. SYNC nodes: git diff files, live repo surface inventory, cross-surface prose claims
    repo_surfaces = _collect_repo_surface_inventory(repo_root)
    sync_claim_re = re.compile(
        r"\b(plugin\.json|gemini-extension\.json|skills\.json|agents\.json|gemini-sync|manifest\w*|ci\s+workflow\w*|downstream|commands/|no\s+changes?\s+to)\b",
        re.IGNORECASE,
    )
    sync_claims: list[dict[str, Any]] = []
    for lineno, line in non_fenced:
        if sync_claim_re.search(line):
            sync_claims.append({"line": lineno, "snippet": " ".join(line.strip().split())[:110]})

    # 6. Optional --standard domain pack token hits
    domain_pack_hits: list[dict[str, Any]] = []
    if standard_paths:
        for sp in standard_paths:
            if not sp.is_file():
                continue
            sp_text = sp.read_text(encoding="utf-8", errors="replace")
            pack_tokens = {
                m.group(1).strip()
                for m in INLINE_BACKTICK_RE.finditer(sp_text)
                if 2 <= len(m.group(1).strip()) <= 40 and " " not in m.group(1).strip()
            }
            matched_tokens = sorted(tok for tok in pack_tokens if tok in raw_text)[:20]
            domain_pack_hits.append({"standard": sp.name, "matched_tokens": matched_tokens})

    nodes: dict[str, Any] = {
        "QUANT": {
            "tables": tables,
            "equations_and_bounds": equations,
            "scalars": scalars,
        },
        "PROOF": {
            "resolved_code_files": resolved_code_files,
            "cli_flags": cli_flag_nodes,
            "determinism_and_storage_claims": proof_claims,
        },
        "DOCS": {
            "headings": headings,
            "acronyms": list(acronyms_seen.values()),
            "vague_qualifiers": vague_qualifiers,
            "cadence_and_normative_claims": normative_claims,
        },
        "OPS": {
            "infra_surfaces": infra_surfaces,
            "auth_and_trust_surfaces": auth_surfaces,
            "concurrency_and_retry_claims": concurrency_claims,
            "rollback_claims": rollback_claims,
            "negative_space_flags": {
                "has_infra_or_deploy_surface": len(infra_surfaces) > 0,
                "has_auth_surface": len(auth_surfaces) > 0,
                "has_explicit_lock_primitive": has_lock_primitive,
                "has_actionable_rollback_signal": has_actionable_rollback,
            },
        },
        "SYNC": {
            "changed_files": git_info.get("changed_files", []),
            "repo_surfaces": repo_surfaces,
            "cross_surface_claims": sync_claims,
        },
    }
    if domain_pack_hits:
        nodes["DOMAIN_PACKS"] = domain_pack_hits

    node_counts = {
        "QUANT": len(tables) + len(equations) + len(scalars),
        "PROOF": len(resolved_code_files) + len(cli_flag_nodes) + len(proof_claims),
        "DOCS": len(headings) + len(acronyms_seen) + len(vague_qualifiers) + len(normative_claims),
        "OPS": len(infra_surfaces) + len(auth_surfaces) + len(concurrency_claims) + len(rollback_claims),
        "SYNC": len(git_info.get("changed_files", [])) + len(sync_claims) + len(repo_surfaces["manifests"]),
    }
    return {
        "node_counts": node_counts,
        "categories": nodes,
    }


def _extract_standard_channel_blocks(standard_paths: list[Path] | None, ch: str) -> list[str]:
    """Extract channel-specific sections from --standard packs to avoid loading all 5 channels into every agent."""
    if not standard_paths:
        return []
    ch_header_re = re.compile(
        r"^##\s+(?:Channel\s+\d+\s*:\s*)?`?(QUANT|PROOF|DOCS|OPS|SYNC)`?\b",
        re.IGNORECASE,
    )
    blocks: list[str] = []
    for sp in standard_paths:
        if not sp.is_file():
            continue
        text = sp.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        channel_sections: dict[str, list[str]] = {}
        current_ch: str | None = None
        for line in lines:
            m = ch_header_re.match(line.strip())
            if m:
                current_ch = m.group(1).upper()
                channel_sections.setdefault(current_ch, []).append(line)
            elif current_ch is not None:
                channel_sections[current_ch].append(line)
        if channel_sections:
            matched = channel_sections.get(ch.upper(), [])
            if matched:
                blocks.append(
                    f"## Domain Standard Slice (`{sp.name}` :: `{ch.upper()}`)\n"
                    + "\n".join(matched).strip()
                )
    return blocks


def _format_channel_node_queue(ch: str, typed_nodes: dict[str, Any]) -> list[str]:
    """Render a compact, token-disciplined pre-parsed category checklist for `slice__<channel>.md`."""
    cats = typed_nodes.get("categories", {})
    cat = cats.get(ch, {})
    bullets: list[str] = []

    if ch == "QUANT":
        if cat.get("tables"):
            tbl_desc = "; ".join(
                f"L{t['start_line']}-{t['end_line']} ({t['cols']}c x {t['rows']}r)"
                for t in cat["tables"][:6]
            )
            bullets.append(f"- Tables ({len(cat['tables'])}): {tbl_desc}")
        if cat.get("equations_and_bounds"):
            eq_desc = "; ".join(
                f"L{e['line']}: `{e['expr']}`" for e in cat["equations_and_bounds"][:10]
            )
            bullets.append(f"- Global Equations & Bounds ({len(cat['equations_and_bounds'])}): {eq_desc}")
        if cat.get("scalars"):
            sc_desc = ", ".join(f"L{s['line']}: `{s['value']}`" for s in cat["scalars"][:14])
            bullets.append(f"- Extracted Scalars ({len(cat['scalars'])}): {sc_desc}")

    elif ch == "PROOF":
        code_files = cat.get("resolved_code_files", [])
        verified_files_cnt = sum(1 for f in code_files if f.get("exists") and not f.get("matched_symbols"))
        pending_files = [f for f in code_files if not f.get("exists") or f.get("matched_symbols")]
        if verified_files_cnt:
            bullets.append(f"- Key 1 Verified Code Paths (skip re-check): `{verified_files_cnt}`")
        if pending_files:
            f_items = []
            for f in pending_files[:8]:
                sym_part = f", syms={f['matched_symbols'][:4]}" if f.get("matched_symbols") else ""
                f_items.append(f"L{f['line']} `{f['path']}` (exists={f['exists']}{sym_part})")
            bullets.append(f"- Code Refs Needing Semantic/Symbol Check ({len(pending_files)}): {'; '.join(f_items)}")

        cli_flags = cat.get("cli_flags", [])
        verified_flags_cnt = sum(1 for fl in cli_flags if str(fl.get("status", "")).startswith("VERIFIED"))
        pending_flags = [fl for fl in cli_flags if not str(fl.get("status", "")).startswith("VERIFIED")]
        if verified_flags_cnt:
            bullets.append(f"- Key 1 Verified CLI Flags (skip re-check): `{verified_flags_cnt}`")
        if pending_flags:
            fl_desc = ", ".join(
                f"L{fl['line']} `{fl['flag']}` [{fl['status']}]" for fl in pending_flags[:10]
            )
            bullets.append(f"- CLI Flags Needing Check ({len(pending_flags)}): {fl_desc}")
        if cat.get("determinism_and_storage_claims"):
            cl_desc = "; ".join(
                f"L{c['line']}: \"{c['snippet']}\"" for c in cat["determinism_and_storage_claims"][:6]
            )
            bullets.append(f"- Storage & Provenance Claims ({len(cat['determinism_and_storage_claims'])}): {cl_desc}")

    elif ch == "DOCS":
        unexpanded = [a for a in cat.get("acronyms", []) if not a["expanded"]]
        if unexpanded:
            ac_desc = ", ".join(f"`{a['token']}`@L{a['first_line']}" for a in unexpanded[:10])
            bullets.append(f"- Unexpanded Domain Acronyms ({len(unexpanded)}): {ac_desc}")
        if cat.get("vague_qualifiers"):
            vq_desc = "; ".join(
                f"L{v['line']}: {', '.join(v['terms'])}" for v in cat["vague_qualifiers"][:6]
            )
            bullets.append(f"- Vague/Promotional Qualifiers ({len(cat['vague_qualifiers'])}): {vq_desc}")
        if cat.get("cadence_and_normative_claims"):
            nc_desc = "; ".join(
                f"L{c['line']}: \"{c['snippet']}\"" for c in cat["cadence_and_normative_claims"][:6]
            )
            bullets.append(f"- Cadence & Rule Statements ({len(cat['cadence_and_normative_claims'])}): {nc_desc}")

    elif ch == "OPS":
        if cat.get("infra_surfaces"):
            inf_desc = "; ".join(
                f"L{i['line']}: {', '.join(i['terms'])}" for i in cat["infra_surfaces"][:6]
            )
            bullets.append(f"- Infra & Runtime Surfaces ({len(cat['infra_surfaces'])}): {inf_desc}")
        if cat.get("auth_and_trust_surfaces"):
            au_desc = "; ".join(
                f"L{a['line']}: {', '.join(a['terms'])}" for a in cat["auth_and_trust_surfaces"][:6]
            )
            bullets.append(f"- Auth & Trust Surfaces ({len(cat['auth_and_trust_surfaces'])}): {au_desc}")
        neg = cat.get("negative_space_flags", {})
        if neg:
            bullets.append(
                f"- Negative-Space Signals: explicit_lock_primitive=`{neg.get('has_explicit_lock_primitive')}`, "
                f"actionable_rollback_signal=`{neg.get('has_actionable_rollback_signal')}`"
            )

    elif ch == "SYNC":
        rs = cat.get("repo_surfaces", {})
        bullets.append(
            f"- Repo Surface Inventory: manifests=`{rs.get('manifests', [])}`, "
            f"skills=`{rs.get('skills_count', 0)}`, commands=`{rs.get('commands_count', 0)}`, "
            f"agents=`{rs.get('agents_count', 0)}`, workflows=`{rs.get('workflows', [])}`"
        )
        if cat.get("cross_surface_claims"):
            sc_desc = "; ".join(
                f"L{c['line']}: \"{c['snippet']}\"" for c in cat["cross_surface_claims"][:6]
            )
            bullets.append(f"- Cross-Surface Claims ({len(cat['cross_surface_claims'])}): {sc_desc}")

    for dp in cats.get("DOMAIN_PACKS", []):
        if dp.get("matched_tokens"):
            bullets.append(
                f"- Domain Pack (`{dp['standard']}`) Matched Tokens: `{', '.join(dp['matched_tokens'][:10])}`"
            )

    if not bullets:
        return []
    return [f"## Key 1 Pre-Parsed `{ch}` Node Queue", "\n".join(bullets)]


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
    standard_paths: list[Path] | None = None,
    ignore_globs: list[str] | None = None,
    sibling_manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Build a zero-token deterministic channel routing, typed-node queue, model-tier, and section-slice plan."""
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
            "node_counts": {ch: 0 for ch in ALL_KEY2_CHANNELS},
            "slices": {},
        }

    git_ctx = _inspect_git_diff_context(doc_path, repo_root, diff_base=diff_base)
    _, sib_changed = _audit_sibling_manifest(rel_doc, repo_root, sibling_manifest_path)
    if sib_changed:
        git_ctx["has_sibling_changes"] = True
    typed_nodes = extract_typed_nodes(
        doc_path,
        repo_root,
        git_ctx=git_ctx,
        standard_paths=standard_paths,
        ignore_globs=ignore_globs,
    )
    node_counts = typed_nodes["node_counts"]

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
        reasons["QUANT"] = f"Parsed {node_counts['QUANT']} QUANT nodes (scalars, units, equations, or tables)."
    else:
        reasons["QUANT"] = "No numbers, formulas, currency, or tables in active scope."

    has_proof = bool(EMBEDDED_PATH_RE.search(inspection_text) or PROOF_SIGNAL_RE.search(inspection_text))
    if has_proof:
        routed_required.add("PROOF")
        reasons["PROOF"] = f"Parsed {node_counts['PROOF']} PROOF nodes (code refs, CLI flags, schemas, or provenance)."
    else:
        reasons["PROOF"] = "No code paths, CLI flags, schemas, or external citations touched."

    has_ops = bool(OPS_SIGNAL_RE.search(inspection_text))
    if has_ops:
        routed_required.add("OPS")
        reasons["OPS"] = f"Parsed {node_counts['OPS']} OPS nodes (infra, cron/trigger, auth, or rollback surfaces)."
    else:
        reasons["OPS"] = "No deployment, cron, auth, infra, or rollback sections touched."

    has_sync = (
        git_ctx["has_sibling_changes"]
        or git_ctx["has_manifest_or_workflow_changes"]
        or bool(SYNC_SIGNAL_RE.search(inspection_text))
    )
    if has_sync:
        routed_required.add("SYNC")
        reasons["SYNC"] = f"Parsed {node_counts['SYNC']} SYNC nodes (sibling edits or manifest/workflow surfaces)."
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
            dirty_channels_from_edits.update(routed_required)

        if git_ctx["has_sibling_changes"]:
            dirty_channels_from_edits.add("SYNC")

        seen_prior_channels: set[str] = set()
        for ch_entry in prior_run.get("channels") or []:
            if not isinstance(ch_entry, dict):
                continue
            ch_name = str(ch_entry.get("channel") or "").upper()
            if ch_name not in ALL_KEY2_CHANNELS:
                continue
            seen_prior_channels.add(ch_name)
            ch_stat = str(ch_entry.get("status") or "GO").upper()
            b_cnt = int(ch_entry.get("blockers", 0))
            m_cnt = int(ch_entry.get("majors", 0))
            if ch_stat != "GO" or b_cnt > 0 or m_cnt > 0:
                failed_prior_channels.add(ch_name)

        for req_ch in routed_required:
            if req_ch not in seen_prior_channels:
                failed_prior_channels.add(req_ch)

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

    # 4. Build Diff-Scoped, Pre-Categorized & Section-Sliced Payloads
    slices_meta: dict[str, dict[str, Any]] = {}
    if emit_slices_dir is not None:
        emit_slices_dir.mkdir(parents=True, exist_ok=True)

    candidate_pool = active_sections if diff_scoped else sections
    preamble_sec = sections[0] if sections and sections[0]["byte_len"] <= 2048 else None

    section_key_by_idx: dict[int, str] = {}
    if sections:
        _counts: dict[str, int] = {}
        for s in sections:
            base = s["heading"]
            _counts[base] = _counts.get(base, 0) + 1
            section_key_by_idx[s["index"]] = base if _counts[base] == 1 else f"{base}#{_counts[base]}"

    for ch in ALL_KEY2_CHANNELS:
        if ch == "DOCS":
            chosen_secs = list(candidate_pool)
        else:
            chosen_secs = [s for s in candidate_pool if ch in section_channel_map[s["index"]]]
            if preamble_sec is not None and all(s["index"] != 0 for s in chosen_secs):
                chosen_secs = [preamble_sec, *chosen_secs]

        if failed_only and dirty_section_keys and ch not in failed_prior_channels:
            dirty_chosen = [
                s
                for s in chosen_secs
                if section_key_by_idx.get(s["index"]) in dirty_section_keys
                or (preamble_sec is not None and s["index"] == preamble_sec["index"])
            ]
            if dirty_chosen:
                chosen_secs = dirty_chosen

        meta_bullets = [f"- Included sections: `{len(chosen_secs)}/{len(sections)}`"]
        if ch == "SYNC" and git_ctx["changed_files"]:
            meta_bullets.append(f"- Modified repository files: `{', '.join(git_ctx['changed_files'][:20])}`")

        header_blocks = [
            f"<!-- TRIP-SITTER SECTION SLICE | channel={ch} | target={rel_doc} | model_tier={CHANNEL_MODEL_TIERS[ch]['tier']} -->",
            f"# Scoped Audit Slice for `{ch}` (`{rel_doc}`)",
            "\n".join(meta_bullets),
        ]
        queue_blocks = _format_channel_node_queue(ch, typed_nodes)
        std_blocks = _extract_standard_channel_blocks(standard_paths, ch)
        body_blocks = [
            f"<!-- lines {s['start_line']}-{s['end_line']} | sha256={s['sha256'][:12]} -->\n{s['content']}"
            for s in chosen_secs
        ]
        all_blocks = (
            header_blocks
            + queue_blocks
            + std_blocks
            + (body_blocks if body_blocks else ["(No relevant sections matched.)"])
        )
        slice_text = "\n\n".join(all_blocks) + "\n"
        slice_bytes = len(slice_text.encode("utf-8"))
        savings_pct = round(max(0.0, (1.0 - (min(slice_bytes, total_bytes) / total_bytes)) * 100.0), 1) if total_bytes else 0.0

        slice_entry: dict[str, Any] = {
            "channel": ch,
            "included_sections": [s["heading"] for s in chosen_secs],
            "section_count": len(chosen_secs),
            "total_sections": len(sections),
            "pre_extracted_nodes": node_counts.get(ch, 0),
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
        "node_counts": node_counts,
        "slices": slices_meta,
    }


HANDOFF_SKIP_DIRS = {
    ".system_generated",
    ".git",
    "__pycache__",
    ".venv",
    ".venv312",
    "venv",
    "node_modules",
    ".tripsitter",
}
HANDOFF_SECRET_RE = re.compile(
    r"(?:^|/)(?:\.env(?:\..+)?|.*(?:secret|token|credential|password|private_key|id_rsa).*|.*\.(?:pem|key|p12|pfx))$",
    re.IGNORECASE,
)
HANDOFF_RAW_EXTS = {
    ".pdf",
    ".xlsx",
    ".xls",
    ".zip",
    ".gz",
    ".tar",
    ".tgz",
    ".log",
    ".tmp",
    ".bak",
    ".html",
    ".xml",
}


def _hash_file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(1048576)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _parse_int_or_none(raw: Any) -> int | None:
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, float) and raw.is_integer():
        return int(raw)
    if isinstance(raw, str) and raw.strip().isdigit():
        return int(raw.strip())
    return None


def _ingest_manifest_record(
    rec: dict[str, Any],
    known_rel_paths: set[str],
    known_name_sizes: set[tuple[str, int]],
    known_hashes: set[str],
) -> None:
    raw_path = ""
    for pk in ("path", "rel_path", "key", "name", "filename", "file_name"):
        val = rec.get(pk)
        if isinstance(val, str) and val.strip():
            raw_path = val.strip().replace("\\", "/").lstrip("/")
            break
    size_val: int | None = None
    for sk in ("size", "size_bytes", "file_size", "bytes"):
        parsed = _parse_int_or_none(rec.get(sk))
        if parsed is not None:
            size_val = parsed
            break
    if raw_path:
        known_rel_paths.add(raw_path)
        if size_val is not None:
            known_name_sizes.add((raw_path, size_val))
            known_name_sizes.add((Path(raw_path).name, size_val))
    for hk in ("sha256", "sha256_16", "md5", "etag"):
        hval = rec.get(hk)
        if isinstance(hval, str) and hval.strip():
            cleaned = hval.strip().strip('"').lower()
            if cleaned and cleaned != "redacted_secret":
                known_hashes.add(cleaned)
                if hk == "sha256" and len(cleaned) >= 16:
                    known_hashes.add(cleaned[:16])


def _load_backup_manifest_entries(
    manifest_paths: list[Path],
) -> tuple[set[str], set[tuple[str, int]], set[str]]:
    """Parse JSON, JSONL, CSV, or plain-text remote backup manifests into lookup sets."""
    known_rel_paths: set[str] = set()
    known_name_sizes: set[tuple[str, int]] = set()
    known_hashes: set[str] = set()

    for mpath in manifest_paths:
        if not mpath.is_file():
            continue
        suffix = mpath.suffix.lower()
        text = mpath.read_text(encoding="utf-8", errors="replace")
        if suffix == ".json":
            try:
                payload = json.loads(text)
            except json.JSONDecodeError:
                payload = None
            records: list[Any] = []
            if isinstance(payload, list):
                records = payload
            elif isinstance(payload, dict):
                for lk in ("entries", "objects", "files", "records", "items"):
                    if isinstance(payload.get(lk), list):
                        records = payload[lk]
                        break
                if not records:
                    for key_path, val in payload.items():
                        if isinstance(val, dict):
                            merged = {"path": key_path, **val}
                            records.append(merged)
                        elif isinstance(val, int):
                            records.append({"path": key_path, "size": val})
            for item in records:
                if isinstance(item, dict):
                    _ingest_manifest_record(item, known_rel_paths, known_name_sizes, known_hashes)
                elif isinstance(item, str) and item.strip():
                    known_rel_paths.add(item.strip().replace("\\", "/").lstrip("/"))
        elif suffix == ".jsonl":
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict):
                    _ingest_manifest_record(obj, known_rel_paths, known_name_sizes, known_hashes)
        elif suffix == ".csv":
            reader = csv.DictReader(text.splitlines())
            for row in reader:
                if isinstance(row, dict):
                    _ingest_manifest_record(row, known_rel_paths, known_name_sizes, known_hashes)
        else:
            for raw_line in text.splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                known_rel_paths.add(line.replace("\\", "/").lstrip("/"))

    return known_rel_paths, known_name_sizes, known_hashes


def audit_handoff_directory(
    handoff_dir: Path,
    repo_root: Path,
    backup_manifests: list[Path] | None = None,
    emit_gap_readme: Path | None = None,
) -> dict[str, Any]:
    """Run a strictly read-only, zero-wipe backup-gap audit on a local session or scratch directory."""
    if not handoff_dir.is_dir():
        return {
            "mode": "audit-handoff",
            "status": "KEY 1: HALLUCINATION RISK / NO-GO",
            "ok": False,
            "handoff_dir": handoff_dir.name or str(handoff_dir),
            "findings": [f"Target handoff directory does not exist: {handoff_dir}"],
            "summary": {
                "total_files": 0,
                "verified_in_backup": 0,
                "needs_agent_triage": 0,
                "raw_intermediate_candidate": 0,
                "do_not_upload_secret": 0,
            },
            "records": [],
            "gap_readme_path": None,
        }

    resolved_handoff = handoff_dir.resolve()
    resolved_repo = repo_root.resolve()
    resolved_readme = emit_gap_readme.resolve() if emit_gap_readme is not None else None

    known_rel_paths, known_name_sizes, known_hashes = _load_backup_manifest_entries(
        backup_manifests or []
    )
    repo_files_by_size: dict[int, list[Path]] = {}
    hashed_repo_sizes: set[int] = set()

    if resolved_repo.is_dir():
        for rf in sorted(resolved_repo.rglob("*")):
            if not rf.is_file() or rf.name == ".DS_Store":
                continue
            r_resolved = rf.resolve()
            if r_resolved.is_relative_to(resolved_handoff):
                continue
            if resolved_readme is not None and r_resolved == resolved_readme:
                continue
            r_parts = rf.relative_to(resolved_repo).parts
            if any(pt in HANDOFF_SKIP_DIRS for pt in r_parts):
                continue
            r_rel = rf.relative_to(resolved_repo).as_posix()
            try:
                r_size = rf.stat().st_size
            except OSError:
                continue
            known_name_sizes.add((r_rel, r_size))
            known_name_sizes.add((rf.name, r_size))
            repo_files_by_size.setdefault(r_size, []).append(rf)

    records: list[dict[str, Any]] = []
    counts = {
        "total_files": 0,
        "verified_in_backup": 0,
        "needs_agent_triage": 0,
        "raw_intermediate_candidate": 0,
        "do_not_upload_secret": 0,
    }

    for candidate in sorted(resolved_handoff.rglob("*")):
        if not candidate.is_file() or candidate.name == ".DS_Store":
            continue
        if resolved_readme is not None and candidate.resolve() == resolved_readme:
            continue
        rel_path_obj = candidate.relative_to(resolved_handoff)
        if any(pt in HANDOFF_SKIP_DIRS for pt in rel_path_obj.parts):
            continue

        rel_posix = rel_path_obj.as_posix()
        size_bytes = candidate.stat().st_size
        counts["total_files"] += 1

        if HANDOFF_SECRET_RE.search(rel_posix):
            sha256_16 = "REDACTED_SECRET"
            classification = "DO_NOT_UPLOAD_SECRET"
            triage_action = "Keep local only; never upload credentials or secrets"
            counts["do_not_upload_secret"] += 1
        else:
            full_sha256 = _hash_file_sha256(candidate)
            sha256_16 = full_sha256[:16]
            in_backup = (
                (rel_posix, size_bytes) in known_name_sizes
                or (candidate.name, size_bytes) in known_name_sizes
                or full_sha256 in known_hashes
                or sha256_16 in known_hashes
            )
            if not in_backup and size_bytes in repo_files_by_size and size_bytes not in hashed_repo_sizes:
                hashed_repo_sizes.add(size_bytes)
                for same_size_repo_file in repo_files_by_size[size_bytes]:
                    try:
                        repo_hash = _hash_file_sha256(same_size_repo_file)
                    except OSError:
                        continue
                    known_hashes.add(repo_hash)
                    known_hashes.add(repo_hash[:16])
                in_backup = full_sha256 in known_hashes or sha256_16 in known_hashes

            if in_backup:
                classification = "VERIFIED_IN_BACKUP"
                triage_action = "Verified in target repo or backup manifest"
                counts["verified_in_backup"] += 1
            elif candidate.suffix.lower() in HANDOFF_RAW_EXTS:
                classification = "RAW_INTERMEDIATE_CANDIDATE"
                triage_action = "Verify whether parsed rows are already in backed-up tables"
                counts["raw_intermediate_candidate"] += 1
            else:
                classification = "NEEDS_AGENT_TRIAGE"
                triage_action = "Inspect in follow-up agent pass before decommissioning"
                counts["needs_agent_triage"] += 1

        records.append(
            {
                "relative_path": rel_posix,
                "size_bytes": size_bytes,
                "sha256_16": sha256_16,
                "classification": classification,
                "triage_action": triage_action,
            }
        )

    gap_count = counts["needs_agent_triage"] + counts["raw_intermediate_candidate"]
    ok = gap_count == 0
    status = "KEY 1: GROUNDED / GO" if ok else "KEY 1: HANDOFF GAPS DETECTED / REVISE"
    findings: list[str] = []
    if not ok:
        findings.append(
            f"Handoff backup gaps detected in `{resolved_handoff.name}`: "
            f"{counts['needs_agent_triage']} NEEDS_AGENT_TRIAGE and "
            f"{counts['raw_intermediate_candidate']} RAW_INTERMEDIATE_CANDIDATE files "
            f"({counts['do_not_upload_secret']} DO_NOT_UPLOAD_SECRET quarantined)."
        )

    emitted_path_str: str | None = None
    if emit_gap_readme is not None:
        emit_gap_readme.parent.mkdir(parents=True, exist_ok=True)
        today_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")
        status_token = "GO" if ok else "HANDOFF_GAPS_DETECTED"
        gap_rows = [r for r in records if r["classification"] != "VERIFIED_IN_BACKUP"]
        lines = [
            "# Local Handoff & Backup-Gap Triage Dossier",
            "",
            f"As_Of_Date: {today_utc} / Target_Folder: {resolved_handoff.name} / Status: {status_token}",
            (
                f"Files_Scanned: {counts['total_files']} / Verified_In_Backup: {counts['verified_in_backup']} / "
                f"Needs_Agent_Triage: {counts['needs_agent_triage']} / "
                f"Raw_Intermediate: {counts['raw_intermediate_candidate']} / "
                f"Secrets_Quarantined: {counts['do_not_upload_secret']}"
            ),
            "",
            "## Unbacked Local Files for Secondary Agent Review",
            "",
            "| Relative_Path | Size_Bytes | SHA256_16 | Classification | Triage_Action |",
            "| :--- | ---: | :--- | :--- | :--- |",
        ]
        if gap_rows:
            for row in gap_rows:
                rel_cell = str(row["relative_path"]).replace("|", "\\|")
                lines.append(
                    f"| {rel_cell} | {row['size_bytes']} | {row['sha256_16']} | "
                    f"{row['classification']} | {row['triage_action']} |"
                )
        else:
            lines.append(
                "| NONE | 0 | NONE | VERIFIED_IN_BACKUP | All non-secret files match backup targets |"
            )
        lines.extend(
            [
                "",
                "## Triage Guardrails",
                "",
                "- **Zero-Wipe Guarantee:** Audit mode performs strictly read-only inspection and deletes or overwrites zero local or remote files.",
                "- **Triage Scope:** Follow-up agents inspect only NEEDS_AGENT_TRIAGE and RAW_INTERMEDIATE_CANDIDATE items before promoting or skipping them.",
                "- **Secret Quarantine:** Files matching DO_NOT_UPLOAD_SECRET remain redacted and excluded from all remote uploads or public logs.",
                "",
            ]
        )
        emit_gap_readme.write_text("\n".join(lines), encoding="utf-8")
        try:
            emitted_path_str = emit_gap_readme.resolve().relative_to(resolved_repo).as_posix()
        except ValueError:
            try:
                emitted_path_str = emit_gap_readme.resolve().relative_to(resolved_handoff).as_posix()
            except ValueError:
                emitted_path_str = emit_gap_readme.name

    return {
        "mode": "audit-handoff",
        "status": status,
        "ok": ok,
        "handoff_dir": resolved_handoff.name,
        "summary": counts,
        "findings": findings,
        "records": records,
        "gap_readme_path": emitted_path_str,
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
        description="Trip Sitter Key 1 Deterministic Grounding Gate, AST Claim Categorizer & SHA-256 Ledger"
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
        dest="abort_on_key1_fail",
        action="store_true",
        default=False,
        help="Short-circuit immediately if Key 1 fails, marking all Key 2 channels SKIPPED_KEY1_FAIL (0 LLM tokens).",
    )
    parser.add_argument(
        "--no-abort-on-key1-fail",
        dest="abort_on_key1_fail",
        action="store_false",
        help="Continue computing Key 2 routing/slices even if Key 1 reports deterministic findings.",
    )
    parser.add_argument(
        "--extract-nodes",
        action="store_true",
        help="Emit tree-sitter-style typed claim categories (QUANT, PROOF, DOCS, OPS, SYNC) and Python AST surfaces.",
    )
    parser.add_argument(
        "--standard",
        type=Path,
        action="append",
        default=[],
        help="Repeatable path to a standard or domain pack Markdown file indexed during Key 1 node extraction.",
    )
    parser.add_argument(
        "--plan-channels",
        action="store_true",
        help="Compute deterministic Key 2 channel routing, model tiers, node counts, and per-section SHA-256 hashes.",
    )
    parser.add_argument(
        "--emit-slices",
        type=Path,
        default=None,
        help="Write pre-categorized, section-sliced Markdown inputs (slice__<channel>.md) into DIR.",
    )
    parser.add_argument(
        "--failed-only",
        "--recheck",
        dest="failed_only",
        action="store_true",
        help="Pass 2+ incremental mode: re-run only channels that failed previously or whose section SHA-256 changed.",
    )
    parser.add_argument(
        "--key1-only",
        action="store_true",
        help="Deterministic Key 1 gate only; skip Key 2 routing/slices cleanly (SKIPPED_KEY1_ONLY).",
    )
    parser.add_argument(
        "--diff-base",
        type=str,
        default=None,
        help="Optional Git ref (e.g., HEAD or origin/main) to scope routing and slices to changed sections.",
    )
    parser.add_argument(
        "--runs-ledger",
        "--ledger-jsonl",
        dest="runs_ledger",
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
        "--max-sentence-words",
        type=int,
        default=0,
        help="Maximum words per prose sentence in --audit-doc mode (0 = disabled; backtick code spans count as 1 word).",
    )
    parser.add_argument(
        "--check-glossary",
        action="store_true",
        default=False,
        help="Verify bidirectional glossary table coverage and first-use acronym ordering in --audit-doc mode.",
    )
    parser.add_argument(
        "--glossary-heading-regex",
        type=str,
        default=DEFAULT_GLOSSARY_HEADING_REGEX,
        help="Regex matching glossary/acronym/term-key headings for --check-glossary.",
    )
    parser.add_argument(
        "--sibling-manifest",
        type=Path,
        default=None,
        help="Path to .tripsitter_siblings.yml/.json (auto-discovered at --repo-root if omitted).",
    )
    parser.add_argument(
        "--ignore-glob",
        action="append",
        default=[],
        help="Repeatable glob pattern for untracked runtime file paths ignored in --audit-doc mode.",
    )
    parser.add_argument(
        "--log-run",
        action="store_true",
        help="Log standalone Key 1 runs and Key 1 fail-fast aborts via telemetry_ledger.py (.tripsitter/runs.jsonl + linked Sheet).",
    )
    parser.add_argument(
        "--environment",
        type=str,
        default="local",
        help="Execution environment label for --log-run (e.g., local, antigravity, gemini-cli, cloud, ci).",
    )
    parser.add_argument(
        "--audit-handoff",
        type=Path,
        default=None,
        help="Read-only non-destructive handoff and backup-gap scan of a local chat, scratch, or worktree directory.",
    )
    parser.add_argument(
        "--backup-manifest",
        type=Path,
        action="append",
        default=[],
        help="Repeatable path to a remote backup manifest (.json, .jsonl, .csv, or text listing) to reconcile against.",
    )
    parser.add_argument(
        "--emit-gap-readme",
        type=Path,
        default=None,
        help="Optional output path for BACKUP_GAP_README.md listing unbacked files for secondary agent triage.",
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
        resolved_standards = [
            _resolve_cli_path(sp, repo_root, must_exist=True) for sp in (args.standard or [])
        ]
        sib_manifest = (
            _resolve_cli_path(args.sibling_manifest, repo_root, must_exist=True)
            if args.sibling_manifest is not None
            else None
        )
        result = audit_document(
            target,
            repo_root,
            args.max_paragraph_words,
            ignore_globs=args.ignore_glob,
            check_glossary=bool(args.check_glossary),
            glossary_heading_regex=args.glossary_heading_regex,
            max_sentence_words=int(args.max_sentence_words),
            sibling_manifest_path=sib_manifest,
        )
        if args.extract_nodes:
            result["typed_nodes"] = extract_typed_nodes(
                target,
                repo_root,
                standard_paths=resolved_standards,
                ignore_globs=args.ignore_glob,
            )
        has_key2_dispatch_plan = bool(
            (args.plan_channels or args.emit_slices is not None or args.failed_only or args.diff_base)
            and not args.key1_only
        )
        want_routing = bool(args.abort_on_key1_fail or has_key2_dispatch_plan or args.key1_only)
        runs_ledger = (
            _resolve_cli_path(args.runs_ledger, repo_root, must_exist=False)
            if args.runs_ledger is not None
            else None
        )
        if args.key1_only:
            result["routing_plan"] = {
                "aborted_on_key1_fail": not bool(result["ok"]),
                "key2_gate_status": "SKIPPED_KEY1_FAIL" if not result["ok"] else "SKIPPED_KEY1_ONLY",
                "required_channels": [],
                "skipped_channels": list(ALL_KEY2_CHANNELS),
                "decisions": {
                    ch: {
                        "channel": ch,
                        "required": False,
                        "status": "SKIPPED_KEY1_FAIL" if not result["ok"] else "SKIPPED_KEY1_ONLY",
                        "reason": "Deterministic --key1-only mode (0 LLM tokens).",
                        **CHANNEL_MODEL_TIERS[ch],
                    }
                    for ch in ALL_KEY2_CHANNELS
                },
                "slices": {},
            }
        elif want_routing:
            slices_dir = (
                _resolve_cli_path(args.emit_slices, repo_root, must_exist=False)
                if args.emit_slices is not None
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
                standard_paths=resolved_standards,
                ignore_globs=args.ignore_glob,
                sibling_manifest_path=sib_manifest,
            )
        if args.log_run:
            if has_key2_dispatch_plan and result["ok"]:
                result["telemetry"] = {
                    "logged": False,
                    "deferred_to_key2": True,
                    "reason": "Key 1 passed; log unified Two-Key run after Key 2 channels finish.",
                }
            else:
                scripts_dir = Path(__file__).resolve().parent
                if str(scripts_dir) not in sys.path:
                    sys.path.insert(0, str(scripts_dir))
                import telemetry_ledger as tl  # noqa: PLC0415

                cfg = tl.resolve_telemetry_config(repo_root=repo_root)
                ledger_file = runs_ledger or Path(cfg["jsonl_ledger"])
                findings_list = result.get("findings", [])
                k1_ok = bool(result["ok"])
                first_finding = findings_list[0][:140] if findings_list else "Key 1 clean"
                ch_rows: list[dict[str, Any]] = [
                    {
                        "channel": "KEY 1",
                        "status": "GO" if k1_ok else "NO-GO",
                        "blockers": 0 if k1_ok else len(findings_list),
                        "majors": 0,
                        "nits": 0,
                        "key_finding": first_finding,
                    }
                ]
                plan_obj = result.get("routing_plan") or {}
                if plan_obj.get("aborted_on_key1_fail"):
                    for ch_name in ALL_KEY2_CHANNELS:
                        ch_rows.append(
                            {
                                "channel": ch_name,
                                "status": "SKIPPED_KEY1_FAIL",
                                "blockers": 0,
                                "majors": 0,
                                "nits": 0,
                                "key_finding": "Aborted on Key 1 NO-GO (0 LLM tokens)",
                            }
                        )
                    ch_reported = "0/5 (SKIPPED_KEY1_FAIL)"
                    verdict_str = "HALLUCINATING -- NO-GO"
                    notes_str = f"Key 1 fail-fast abort ({len(findings_list)} findings): {first_finding}"
                elif not k1_ok:
                    ch_reported = "Key 1 NO-GO (standalone)"
                    verdict_str = "HALLUCINATING -- NO-GO"
                    notes_str = f"Standalone Key 1 NO-GO ({len(findings_list)} findings): {first_finding}"
                else:
                    ch_reported = "Key 1 GO (Key 2 not dispatched)"
                    verdict_str = "DRIFTING -- REVISE"
                    notes_str = "Standalone Key 1 deterministic check passed (Key 2 blind panel not run)."

                rec = tl.append_run(
                    repo_root=repo_root,
                    ledger_path=ledger_file,
                    target_doc=str(result["doc_path"]),
                    final_verdict=verdict_str,
                    key1_status="GO" if k1_ok else "NO-GO",
                    blockers=0,
                    majors=0,
                    nits=0,
                    channels_reported=ch_reported,
                    environment=args.environment,
                    doc_sha256=str(result["doc_sha256"]),
                    summary_notes=notes_str,
                    channels=ch_rows,
                    sync_sheet=bool(cfg["enabled"] and cfg["auto_sync_sheet"]),
                    sheet_id=str(cfg.get("sheet_id") or ""),
                    webhook_url=str(cfg.get("webhook_url") or ""),
                )
                result["telemetry"] = {
                    "logged": True,
                    "run_id": rec["run_id"],
                    "sheet_sync_status": rec["sheet_sync_status"],
                }
    elif args.audit_handoff:
        handoff_p = _resolve_cli_path(args.audit_handoff, repo_root, must_exist=True)
        manifests = [
            _resolve_cli_path(mp, repo_root, must_exist=True)
            for mp in (args.backup_manifest or [])
        ]
        readme_p = (
            _resolve_cli_path(args.emit_gap_readme, repo_root, must_exist=False)
            if args.emit_gap_readme is not None
            else None
        )
        result = audit_handoff_directory(
            handoff_p,
            repo_root,
            backup_manifests=manifests,
            emit_gap_readme=readme_p,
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
        tnodes = result.get("typed_nodes")
        if isinstance(tnodes, dict):
            print(f"  typed_node_counts: {tnodes.get('node_counts')}")
        plan = result.get("routing_plan")
        if isinstance(plan, dict):
            print(f"  key2_gate: {plan['key2_gate_status']}")
            print(f"  required_channels: {plan['required_channels']}")
            print(f"  skipped_channels:  {plan['skipped_channels']}")
            for ch in ALL_KEY2_CHANNELS:
                dec = plan["decisions"][ch]
                sl = plan.get("slices", {}).get(ch, {})
                sec_info = (
                    f" | nodes={sl.get('pre_extracted_nodes', 0)} | sections={sl.get('section_count')}/{sl.get('total_sections')} ({sl.get('slice_bytes')} B)"
                    if sl
                    else ""
                )
                print(f"    - {ch:5s} [{dec['tier']:9s}]: {dec['status']}{sec_info} -- {dec['reason']}")
        tel = result.get("telemetry")
        if isinstance(tel, dict) and tel.get("logged"):
            print(f"  telemetry_run_id: {tel['run_id']} ({tel['sheet_sync_status']})")
        if result.get("mode") == "audit-handoff":
            summary = result.get("summary") or {}
            print(
                f"  handoff_summary: total={summary.get('total_files', 0)} | "
                f"verified={summary.get('verified_in_backup', 0)} | "
                f"triage={summary.get('needs_agent_triage', 0)} | "
                f"raw={summary.get('raw_intermediate_candidate', 0)} | "
                f"secrets={summary.get('do_not_upload_secret', 0)}"
            )
            if result.get("gap_readme_path"):
                print(f"  gap_readme_path: {result['gap_readme_path']}")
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
