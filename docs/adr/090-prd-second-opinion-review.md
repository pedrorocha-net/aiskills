---
subject: prd-second-opinion-review
relates: [37, 39, 89]
---

# PRD Second-Opinion Review and Verified Read-Only CLI Mode

## Status

Accepted. Amends ADR-089.

## Context

Previously, obtaining a second-opinion review on a Product Requirements Document (PRD) across AI providers required the user to manually invoke an auxiliary skill (such as `claude-review`) after authoring the PRD.

While ADR-089 established personal AI configuration (`~/.aet/config.json`) and two-tier model routing (`fast` and `frontier`), it focused on orchestrator stage execution using a single primary provider. Planning workflows (`aet-plan` and `aet-pipeline-plan`) lacked an opt-in mechanism to automatically solicit an independent critique from an alternate provider before presenting the PRD to the human operator.

Running secondary AI CLI tools autonomously during planning introduces three key challenges:

1. **Accidental mutations:** Agentic CLI tools default to execution environments that may write or modify repository files if not strictly bounded.
2. **Provider coupling:** Model identifier schemes vary across providers (`claude` vs. `gemini` vs. `moonshot`), making primary workflow model routing (fast/frontier) incompatible with secondary reviewer flags.
3. **Workflow ordering:** In `aet-pipeline-plan`, the PRD human review gate was originally placed after story creation and atomic plan generation; receiving second-opinion feedback after ticket breakdown required discarding and regenerating plans whenever the PRD needed revision.

## Decision

1. **Verified Read-Only Execution via `CLIAdapter.readonly_review_argv`:**
   Read-only review invocation is defined as a first-class capability on `CLIAdapter` (`src/aet/cli_adapter.py`) via `readonly_review_argv: tuple[str, ...] | None`.
   - For `claude`, it specifies:

     ```python
     readonly_review_argv = (
         "-p",
         "--no-session-persistence",
         "--tools", "Read,Grep,Glob",
         "--strict-mcp-config",
     )
     ```

     The prompt is supplied via standard input with plain text output, strictly avoiding write-capable execution flags such as `--dangerously-skip-permissions`.
   - Adapters without enforceable read-only flags (such as `agy` and `kimi`) leave `readonly_review_argv = None`. Only adapters with a verified `readonly_review_argv` are valid reviewer providers.
   - Defense-in-depth: `aet plan review-prd` captures `git status --porcelain` before and after the run, failing closed if any repository path is altered.

2. **Personal `prd_reviewer` Configuration (Amends ADR-089):**
   Personal AI configuration is extended to support an optional `prd_reviewer` field across personal configuration tiers:
   - Environment: `AET_WORK_CONFIG`
   - Per-project user config: `~/.aet/{slug}/config.json`
   - Global user config: `~/.aet/config.json`
   - In accordance with ADR-089, `prd_reviewer` is forbidden in committed `.agents/aet-config.json` to keep personal tooling choices out of version control.
   - Setting `"prd_reviewer": "none"` explicitly disables the reviewer for a given project, overriding a global default.
   - Verified via `aet configure --prd-reviewer <provider>` and inspected via `aet setup verify`.

3. **Deterministic Runner Command (`aet plan review-prd`) and Fail-Open Posture:**
   Consistent with ADR-039 (namespace taxonomy: deterministic operations belong in code, not skill prose), review execution is implemented in `aet plan review-prd`:
   - Uses `.agents/templates/prd-review-prompt.md` with explicit data-vs-instruction framing to guard against prompt injection.
   - Reviewer model defaults to the reviewer tool's native default rather than ADR-089's fast/frontier tiers, with an explicit `--model` override option.
   - Default execution timeout is 180 seconds, ensuring subprocess completion before typical host agent timeouts.
   - Under `--if-configured`, any failure (unconfigured, missing binary, auth failure, timeout, non-zero exit) emits a warning to stderr and exits 0 (fail-open), ensuring optional second-opinion reviews never block planning.

4. **Shift-Left Planning Pipeline Integration (`aet-plan` and `aet-pipeline-plan`):**
   - In `aet-plan` (`create-prd` step 6), `aet plan review-prd <prd-path> --if-configured` runs after PRD generation. Output is treated strictly as data and displayed verbatim alongside the PRD.
   - In `aet-pipeline-plan` (Step 1), the review and human `HARD GATE` are repositioned to immediately follow `create-prd`, prior to `create-stories` and `plan`. The human and reviewer evaluate the PRD before time is invested in ticket decomposition.
   - Agents are explicitly instructed not to auto-edit the PRD based on reviewer output; feedback is presented to the human operator for judgment.

## Consequences

- Users running any primary AI agent can opt in to automated second-opinion reviews from another configured provider (e.g. Claude Code) during PRD authoring.
- Sandboxed, verified read-only flags eliminate the risk of external reviewer CLIs mutating the workspace.
- Shifting the human gate before story breakdown in `aet-pipeline-plan` prevents wasted ticket-generation cycles when PRD revisions are needed.
- Unconfigured, offline, or rate-limited reviewer CLIs fail open, keeping the planning loop reliable.
