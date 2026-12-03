---
name: feria-context-sync
description: >-
  Use after any code or config change in Feria-Sim to verify and update AGENTS.md,
  docs/AI_CONTEXT.md, and README.md so AI agent context stays synchronized with the codebase.
---

# Feria Context Sync

Keeps project documentation (`AGENTS.md`, `docs/AI_CONTEXT.md`, `README.md`) synchronized with the actual code, tests, API routes, and CLI commands.

## Verification and Update Steps

1. Run the verification script from the `Feria-Sim` repository root:
   ```powershell
   python .agents/skills/feria-context-sync/scripts/check_context.py
   ```
2. Compare the script output (test count, `CONFIG_DEFAULTS`, HTTP endpoints in `web.py`, CLI commands in `cli.py`, current git commit) with the sections in `AGENTS.md` and `docs/AI_CONTEXT.md`.
3. Update the module/API/CLI/config tables and the `Last context update` line in `docs/AI_CONTEXT.md` if there are discrepancies.
4. Ensure tests pass (`python -m unittest discover -s tests -v`).
