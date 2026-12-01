# Contributing to Trip Sitter

Trip Sitter keeps its runtime dependency footprint at **zero third-party Python packages** (`Python 3.9+` standard library only) and enforces `<= 8,192 B` per skill (`<= 48,000 B` combined across all `7` skills).

## Pre-PR Verification Checklist

Run these commands from the repository root before opening a Pull Request:

```bash
# 1. Whenever editing GEMINI.md, docs/ARCHITECTURE.md, agents/*.md,
#    skills/*/SKILL.md, or resources/standards/**/*.md, rebuild & verify mirrors:
python3 scripts/sync_gemini_bundle.py --build --verify

# 2. Run Key 1 strict manifest, byte-budget, link, and hygiene gate:
python3 scripts/grounding_check.py --strict

# 3. Audit modified Markdown documentation or standards (including AST CLI/symbol & node checks):
python3 scripts/grounding_check.py --audit-doc README.md
python3 scripts/grounding_check.py --audit-doc docs/ARCHITECTURE.md --extract-nodes --plan-channels

# 4. Run the full unit, sync, telemetry, and ledger tamper-detection test suite:
python3 -m unittest discover -s tests -v
```

## Contribution Guidelines

- **Promote Recurring Catches to Key 1**: Whenever a blind review catches a mechanical defect (Python `ast` CLI flags/symbols, regex, schema, file path, byte cap, or hash check), add a deterministic rule in [scripts/grounding_check.py](scripts/grounding_check.py) and a unit test in [tests/test_grounding_check.py](tests/test_grounding_check.py).
- **Keep Core Channels Orthogonal**: Specialized domain rules and custom token patterns belong in optional packs under `resources/standards/packs/` rather than bloating the 5 core `agents/trip-*.md` prompts.
- **Zero Secrets or Local Paths**: Never commit `.tripsitter/`, `.tripsitter.json`, `.env`, hardcoded Google Sheet or Apps Script Web App IDs, `/Users/` or `/home/` workstation paths, or Unicode emojis.
