# Standard: Architecture & Technical Documentation Specifications

Every software design doc, technical specification, architecture overview, and operational playbook audited by Trip Sitter (`trip-docs` + `trip-proof` + `trip-ops`) should satisfy these universal invariants.

## 1. Internal Consistency & Structural Integrity
- **Zero Contradictions**: Every requirement, count, schedule, and schema boundary must agree across all sections of the document.
- **Zero Stubs or Corrupted Text**: Eliminate `TBD`, `TODO`, `FIXME`, `PLACEHOLDER` markers, unbalanced formatting, truncated identifiers, and uncontextualized commit hashes.
- **Explicit Scope & Non-Goals**: State clearly what the system owns and what it intentionally excludes.

## 2. Verifiable Ground Truth
- **Real Paths & Interfaces**: Every cited file path, CLI flag, API endpoint, config key, and schema column must exist on disk (or be explicitly marked `[NEW]` in a proposal).
- **Single-Writer Ownership & Failure Modes**: Document which process writes each shared store, how concurrent runs lock, and how failures recover or roll back.

## 3. Clarity & Scannability
- **First-Mention Expansion**: Expand project-specific codes and specialist acronyms on first use or provide a concise term key.
- **Clean Tables & Short Paragraphs**: Avoid cramming multiple unrelated metrics into one slash-separated cell; keep narrative paragraphs concise (`<= 120` words) and summarize complex tables with `2-4` crisp bold-lead-in takeaways.
- **Zero Fluff & Portable Paths**: Replace marketing qualifiers (`seamless`, `robust`, `effortless`) with exact mechanisms, use uppercase ASCII status tokens (`GO`, `NO-GO`, `BLOCKER`, `MAJOR`, `NIT`, `NOT_RUN`), and use repository-relative POSIX forward-slash paths.
