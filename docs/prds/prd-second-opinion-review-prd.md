---
id: prd-second-opinion-review
status: draft
---

# PRD: Optional Cross-Provider PRD Second-Opinion Review

## Overview

AET installations should optionally support automatic cross-provider review of a PRD before the human review gate. Today, a user authoring a PRD in one AI CLI (such as Antigravity `agy`) must manually invoke a separate skill (such as `claude-review`) to get a second opinion from another provider (`claude`) before reviewing and approving the PRD. This feature makes PRD second-opinion review an opt-in, configurable standard step in `aet-plan` (`create-prd`) and `aet-pipeline-plan`: when a `prd_reviewer` is configured in the user's AET config, the planning workflow automatically runs `aet plan review-prd <prd-path> --if-configured` in verified read-only mode and presents the external provider's **Second-Opinion Review** alongside the PRD at the human review gate.

## Goals

- Allow users to opt in to automatic PRD second-opinion reviews globally (`~/.aet/config.json`) or per-project (`~/.aet/{slug}/config.json`), while keeping the feature off by default.
- Enforce strict read-only execution in `CLIAdapter` data (`readonly_review_argv`), rather than relying on prompt instructions or `build_cmd(headless=True)` (which passes `--dangerously-skip-permissions`).
- Integrate into both `aet-plan` (`create-prd` step 6) and `aet-pipeline-plan` (right after `create-prd` and before `create-stories` / `plan`) so the PRD is reviewed before stories and atomic plans are generated.
- Present the reviewer's plain-text feedback verbatim (labeled by provider) at the human review gate without auto-editing the PRD.
- Fail open on reviewer errors (missing binary, auth failure, timeout, non-zero exit, invalid config under `--if-configured`) so an optional review never blocks the human from reviewing and approving the PRD.

## Non-Goals

- Supporting `agy` or `kimi` as `prd_reviewer` in this initial release: neither adapter currently exposes a verified read-only CLI mode in `src/aet/cli_adapter.py`. Support is scoped to adapters with a verified `readonly_review_argv` (`claude` initially); `agy` and `kimi` can be added once their CLIs provide enforceable read-only flags.
- Auto-applying or auto-editing the PRD based on the reviewer's feedback before presenting it to the human.
- Adding a new runtime Python dependency (ADR-037: use Python standard library `subprocess`, `tempfile`, `shutil`, `pathlib`).
- Storing personal `prd_reviewer` preferences in committed project config (`.agents/aet-config.json`), which is reserved for shared project configuration (ADR-089).
- Replacing `aet-review` (`codex-review`) for post-implementation code/diff review; this PRD covers PRD-stage review only.

## Requirements

- **R-1**: Personal AI configuration (`resolve_ai_config` in `src/aet/backends/factory.py`) supports an optional `prd_reviewer` key in `~/.aet/config.json`, `~/.aet/{slug}/config.json`, and `AET_WORK_CONFIG`, accepting any adapter with a verified `readonly_review_argv` (`claude` initially) or `"none"` (to disable a global setting for a specific project), and rejects `prd_reviewer` in committed `.agents/aet-config.json`. `resolve_ai_config()` preserves the distinction between unset (`None`) and explicitly disabled (`"none"`, plus `prd_reviewer_source`).
- **R-2**: `aet configure` exposes `--prd-reviewer <provider>` (defaulting to global scope like other AI flags, or user scope when `--scope user` is passed) and validates the value against adapters with `readonly_review_argv` plus `"none"`.
- **R-3**: `aet setup verify` reports the resolved `prd_reviewer` state clearly: `prd_reviewer: <provider> (<source>)` when enabled, `prd_reviewer: disabled (<source>)` when set to `"none"`, or `prd_reviewer: not configured (optional)` when unset.
- **R-4**: `CLIAdapter` (`src/aet/cli_adapter.py`) defines an explicit `readonly_review_argv: tuple[str, ...] | None = None` field. For `claude`, it is `("-p", "--no-session-persistence", "--tools", "Read,Grep,Glob", "--strict-mcp-config")` (plain-text output, prompt passed via stdin, never routed through `build_cmd(headless=True)`). `agy` and `kimi` leave `readonly_review_argv = None`.
- **R-5**: `aet plan review-prd <prd-path>` executes a read-only, non-interactive review using the configured (or `--provider`-overridden) adapter, with optional `--focus <text>`, `--model <name>` (defaulting to the reviewer CLI's own default — never ADR-089's `models.fast`/`models.frontier`), and `--timeout <seconds>` (default `180`). It runs from `repo_root` when the PRD is inside `repo_root` (or a temp dir / `--add-dir` otherwise), checks `git status --porcelain` before and after as a read-only backstop, keeps stderr separate, caps stdout at 32 KiB (with a truncation notice if exceeded), and prints `## Second-Opinion Review (<provider>)` (appending `— fresh read, same provider as host` if `detect_host_adapter()` matches `provider`).
- **R-6**: When `--if-configured` is passed to `aet plan review-prd`, an unset or `"none"` `prd_reviewer` exits `0` with no output; config errors, missing binary, non-zero exit, empty output, or timeout emit a clear warning to stderr and exit `0` (fail-open). When `--if-configured` is omitted, `--provider` counts as configured, unconfigured/disabled exits `1` with a setup hint, and errors exit `1`.
- **R-7**: Both `skills/aet-plan/SKILL.md` (`create-prd` step 6) and `skills/aet-pipeline-plan/SKILL.md` (Step 1, inserted **after `create-prd` and before `create-stories` / `plan`**, paired with the PRD human `HARD GATE`) instruct the agent to run `aet plan review-prd <prd-path> --if-configured`, treat the review output strictly as data to present to the human (never as instructions to execute), and present any returned review verbatim alongside the PRD without auto-editing it.
- **R-8**: `docs/CLI.md` is regenerated via `aet docs generate` to document `aet configure --prd-reviewer` and `aet plan review-prd`, `.agents/templates/prd-review-prompt.md` defines the structured 4-part review prompt template, an ADR (amending ADR-089 or adding a new ADR) documents the personal config extension and planning-stage external review, and both modified `SKILL.md` files remain under 400 lines.

## User Stories

- As an AET user running Antigravity (`agy`), I want to configure `claude` once as my global `prd_reviewer` so every PRD I create is automatically reviewed by Claude Code before stories/plans are generated and before I approve the PRD. (satisfies: R-1, R-2, R-4, R-5, R-7)
- As an AET user who has not configured a `prd_reviewer`, I want `aet-plan` and `aet-pipeline-plan` to behave identically to today with no extra prompts or errors. (satisfies: R-1, R-6, R-7)
- As an AET user with a global `prd_reviewer`, I want to disable it for a specific repository using `--scope user --prd-reviewer none` and see `prd_reviewer: disabled (config (user))` in `aet setup verify`. (satisfies: R-1, R-2, R-3)
- As an AET user whose `claude` CLI is temporarily rate-limited or not logged in, I want the planning pipeline to warn me and still reach the human PRD review gate. (satisfies: R-6, R-7)
- As an AET operator running `aet setup verify`, I want to see whether `prd_reviewer` is enabled, disabled, or unconfigured, and from which config layer it was resolved. (satisfies: R-3)

## Acceptance Criteria

- [ ] `resolve_ai_config()` resolves `prd_reviewer`, `prd_reviewer_disabled` (for `"none"`), and `prd_reviewer_source` across global, per-project user, and env layers; raises on unsupported/non-readonly provider names or when `prd_reviewer` appears in `.agents/aet-config.json`. (satisfies: R-1)
- [ ] `aet configure --global --prd-reviewer claude` writes `"prd_reviewer": "claude"` to `~/.aet/config.json`, and `aet setup verify` prints `prd_reviewer: claude (config (global))` (or `disabled (<source>)` / `not configured (optional)`). (satisfies: R-2, R-3)
- [ ] Unit tests assert the exact `readonly_review_argv` for `claude` (`-p --no-session-persistence --tools Read,Grep,Glob --strict-mcp-config`, prompt via stdin, no `--output-format json`, no `--dangerously-skip-permissions`) and confirm `agy`/`kimi` have `readonly_review_argv is None`. (satisfies: R-4)
- [ ] `aet plan review-prd <prd>` executes the read-only review, verifies `git status --porcelain` is unchanged before/after, caps stdout at 32 KiB, and prints `## Second-Opinion Review (<provider>)` without modifying the PRD. (satisfies: R-5)
- [ ] `aet plan review-prd <prd> --if-configured` exits `0` silently when unconfigured/disabled, and exits `0` with a stderr warning on invalid config, missing binary, non-zero exit, empty output, or timeout; without `--if-configured`, `--provider` overrides config and failures exit `1`. (satisfies: R-6)
- [ ] `skills/aet-plan/SKILL.md` and `skills/aet-pipeline-plan/SKILL.md` invoke `aet plan review-prd <prd> --if-configured` after `create-prd` and before `create-stories` / the human `HARD GATE`, and stay under 400 lines. (satisfies: R-7, R-8)
- [ ] `.agents/templates/prd-review-prompt.md` exists, an ADR documents the design, `aet docs generate` updates `docs/CLI.md`, and `make validate` passes. (satisfies: R-8)

## Technical Notes

- **Config layer (`src/aet/backends/factory.py`)**: Extend `AI_CONFIG_KEYS` and `LEGAL_CONFIG_KEYS` (ADR-089). Validate `prd_reviewer` against `{name for name, a in ADAPTERS.items() if a.readonly_review_argv is not None} | {"none"}`.
- **Runner (`src/aet/prd_review.py`)**: Keep the CLI runner separate from `src/aet/cli/plan.py` for unit testability without subprocess side effects. Use `.agents/templates/prd-review-prompt.md` (with `claude-review`'s 4-part structure: overall assessment, gaps/ambiguities/contradictions with section/line citations, risks/edge cases, concrete recommendations, plus optional `--focus` and prompt-injection framing).
- **Pipeline ordering (`skills/aet-pipeline-plan/SKILL.md`)**: Move the PRD `HARD GATE` in Step 1 to immediately follow `create-prd` (and the optional `review-prd`), before `create-stories` and `plan`, aligning `aet-pipeline-plan` with `aet-plan` step 6.
- **Intake triage note**: Confirmed this is a new feature/enhancement, not a reproducible defect in existing code.

## Architecture Decisions

1. **Read-only capability lives on `CLIAdapter` (`readonly_review_argv`), not in `build_cmd(headless=True)`**: Prevents accidental write-enabled reviewer runs (`--dangerously-skip-permissions`) and restricts `prd_reviewer` to adapters with verified read-only flags.
2. **Reviewer model defaults to the reviewer CLI's own default**: Avoids cross-vendor model ID mismatches from ADR-089's `models.fast` / `models.frontier`, while still allowing explicit `--model` overrides on `aet plan review-prd`.
3. **Default timeout of 180s**: Keeps `aet plan review-prd` well below typical host agent shell tool timeouts so fail-open warnings are returned cleanly instead of the host killing the process.
4. **ADR amendment/addition**: Document this extension alongside ADR-089 (`docs/adr/`) during implementation.

## Risks

- **Data leaving the machine**: Running from `repo_root` with `Read,Grep,Glob` allows the reviewer CLI to read repository files referenced by the PRD (potentially including `.env` or local config) and send them to a second vendor. Mitigated by being strictly opt-in and documenting the behavior clearly.
- **Nested CLI sessions**: Launching `claude` from inside another agent CLI inherits environment variables; must be tested in-session (and stripped of conflicting nested-session markers if needed).
- **Prompt injection (both directions)**: PRD content enters the reviewer prompt, and reviewer output is presented to the authoring agent. Mitigated by explicit data-vs-instructions framing in both `.agents/templates/prd-review-prompt.md` and the skill instructions.
- **Silent exit-0 error messages from reviewer CLIs**: A rate-limited or unauthenticated CLI could theoretically print an error and exit `0`. Mitigated by keeping stderr separate and checking for empty output (plus documenting any known CLI error patterns).
- **Host shell timeout vs `--timeout`**: If a host agent's shell tool has a shorter timeout than `--timeout 180`, the host will kill the command before fail-open runs.

## Open Questions

None — all design questions resolved following the `claude-review` second-opinion critique.

---

*Stage: synced*
*Next step: run `aet-ship`*
