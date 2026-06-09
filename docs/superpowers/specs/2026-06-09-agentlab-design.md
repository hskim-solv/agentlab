# agentlab Design Spec

Date: 2026-06-09
Status: Design review draft
Implementation status: Not started

## 1. Purpose

`agentlab` is a local-first CLI for evaluating whether coding-agent harness configuration improves outcomes on a user's own repositories and tasks.

The product should answer one practical question:

> Which parts of my coding-agent setup should I keep, revise, remove, or selectively enable for this repo?

The MVP should evaluate configuration, not model capability in general. It should not become a public benchmark, hosted leaderboard, generic prompt-eval framework, or full observability platform.

## 2. Refined Problem

Teams increasingly maintain repo instructions, rules files, skills, hooks, commands, MCP servers, and subagents. These additions are often judged by intuition even though they can increase cost, latency, confusion, false confidence, or review toil.

`agentlab` should provide controlled local experiments over:

- private repo tasks
- deterministic evaluation commands
- repeated agent runs
- comparable harness configurations
- decision-oriented reports

The unit of evaluation is:

```text
task x agent adapter x harness config x repeat
```

The MVP should make this loop work before adding broader integrations.

## 3. Product Boundary

### MVP Scope

The first useful MVP should include:

- local task directory format
- local runner
- shell adapter for runner smoke tests
- Codex CLI and Claude Code adapters as the first real product adapters
- rules feature materialization
- hooks feature materialization and hook result capture
- skills feature only if adapter-specific materialization is concrete and testable
- config matrix generation
- deterministic evaluation command
- repeated runs
- markdown/json reporting

### Deferred

These are explicitly out of MVP:

- MCP server lifecycle
- subagent orchestration
- command/workflow ablation
- GitHub/Jira/Linear import
- historical PR task generation
- Docker-only task model
- HTML dashboard
- hosted SaaS
- public leaderboard
- LLM judge as primary scorer
- automatic rule rewriting
- automatic skill generation

## 4. Differentiation

`agentlab` should not compete as another fixed public benchmark. Its wedge is private decision support across the coding agents teams already use.

Existing tools and research validate parts of the thesis:

- Scylla validates ablation and Cost-of-Pass analysis.
- HarnessBench validates comparing coding-agent harnesses with hidden tests, cost, and latency.
- Harness-Bench validates configuration-level harness effects.
- Harbor and Terminal-Bench provide useful task/runner patterns.
- Inspect AI provides a possible future eval backend.
- Promptfoo, LangSmith, Langfuse, and DeepEval are useful adjacent eval/trace tools but do not directly solve repo-local coding-agent harness ablation.
- SWE-Factory, SWE-Bench++, and SWE-rebench are relevant future task-generation references, not MVP foundations.

The product should differentiate by combining:

- private repo/task set
- local-first execution
- vendor-specific config materialization
- Codex CLI and Claude Code as first-class early adapters
- feature-level ablation
- deterministic scoring first
- keep/revise/remove recommendations

## 5. MVP Experiment Design

The default MVP matrix should be:

```text
baseline
rules_only
hooks_only
full
full_minus_rules
full_minus_hooks
```

If skills are included:

```text
skills_only
full_minus_skills
```

This supports both direct feature effects and full-config interaction checks. The report must treat small task sets as directional evidence, not statistical certainty.

## 6. Core Abstractions

### Task

Defines what the agent must do and how the result is scored.

Required fields:

- `id`
- `repo`
- `base_commit`
- `instruction`
- `eval_command`
- `timeout_sec`

Optional fields:

- `setup_command`
- `metadata`
- `dockerfile`
- `expected_failure_command`
- `oracle_patch`
- `rubric`

### AgentAdapter

Runs one coding agent under a prepared workspace and harness config.

Initial adapters:

- `shell`: smoke tests and examples
- `codex_cli`: first real adapter
- `claude_code`: second real adapter, included in MVP scope

The shell adapter is not enough to prove product value. It only proves runner mechanics.

Codex CLI and Claude Code should run the same task/config matrix where possible. The report should separate:

- harness-feature effect within one adapter
- adapter effect under the same logical harness config
- cases where feature materialization is not equivalent across adapters

### HarnessConfig

Logical feature bundle for one run.

Examples:

- rules off/on
- hooks off/on
- skills off/on, if supported

### FeatureMaterializer

Vendor-specific implementation of a logical feature.

Examples:

- rules -> `AGENTS.md` or equivalent
- hooks -> Codex or Claude Code hook config/scripts
- skills -> Codex or Claude Code skill directories/references, if supported safely

This abstraction exists because rules, hooks, and skills are not portable across agent vendors.

### RunResult

Stores execution evidence:

- task id
- agent id
- config id
- repeat index
- start/end time
- exit code
- eval pass/fail
- logs path
- diff path
- latency
- optional token/cost fields
- hook events, if present

## 7. Task Format

MVP tasks should be directory-based and YAML-defined.

Minimum example:

```yaml
id: auth-bug-001
repo: ../repo
base_commit: abc123
instruction: |
  Fix the login redirect bug.
setup_command: ./scripts/setup-dev.sh
eval_command: pytest tests/auth
timeout_sec: 1800
metadata:
  task_type: bugfix
  language: python
```

Docker should be optional in MVP. Requiring Docker from day one raises setup burden and may slow product validation. The task model should still leave room for Docker-backed tasks later.

Base health checks should run before agent execution:

- checkout base commit
- run setup
- run eval command
- record whether the task is valid, already passing, broken, or flaky

Flaky detection should start simple:

- run the eval command at least twice before agent execution when validation mode is enabled
- mark inconsistent results as flaky
- exclude flaky tasks from strong recommendations

## 8. Runner Recommendation

Build a small local runner first.

Minimum runner responsibilities:

- create isolated workspace, preferably via git worktree or copied checkout
- apply the selected harness config
- run setup command
- invoke the selected adapter
- collect stdout/stderr
- collect git diff
- run evaluation command
- persist run evidence
- clean up or retain workspace based on debug settings

Do not start by integrating Harbor or Inspect AI. Keep a backend boundary so those can be added later if the local runner becomes a liability.

## 9. Metrics

### Essential MVP Metrics

- evaluation pass/fail
- pass rate
- latency
- run exit code
- diff size
- files touched
- eval log path
- hook invocation count
- hook failure count
- false completion proxy: agent exits successfully but eval fails

### Optional or Deferred Metrics

- exact token count
- exact dollar cost
- coverage delta
- LLM review score
- rule violation count
- MCP call quality
- subagent conflict rate
- review toil

### Cost-of-Pass

Use this definition only when reliable cost data exists:

```text
Cost-of-Pass = total known cost / successful runs
```

If token or cost data is unavailable, the report should say cost is unavailable. It should not fabricate precision. The MVP can still report latency per pass and attempts per pass.

## 10. Reporting

MVP output:

```text
results/
  runs.jsonl
  summary.json
  report.md
  logs/
  diffs/
```

The report should include:

- executive summary
- best config by pass rate
- best config by latency per pass
- best config by Cost-of-Pass, when available
- feature-level comparison
- full-minus-one comparison
- per-task table
- failure clusters
- hook impact summary
- uncertainty warning
- keep/revise/remove/selectively-enable/inconclusive recommendation

Recommendations must be conservative. With small task sets, the report should prefer `inconclusive` over false confidence.

## 11. Risks

### Weak Private Task Supply

Users may not have good tasks. The MVP should make manual task creation small and clear. Historical PR import can come later.

### Shell Adapter Overvalidation

A shell-only MVP may prove the runner but not the product. Codex CLI and Claude Code adapters are needed before claiming product-market signal.

### Vendor-Specific Complexity

Rules, hooks, and skills do not mean the same thing across agents. The MVP should include Codex CLI and Claude Code, but keep logical abstractions vendor-neutral and report materialization gaps instead of pretending exact parity.

### Flaky or Invalid Tasks

Bad tasks can produce misleading recommendations. The runner must include base health checks and flaky-task marking.

### Overclaiming

Small sample sizes and nondeterministic agents make strong claims risky. Reports should expose uncertainty and avoid automatic strong recommendations.

### Existing Tool Absorption

Harbor, Inspect, HarnessBench-style projects, or coding-agent vendors could absorb this idea. `agentlab` should defend itself with local-first privacy, private task workflows, and decision-oriented ablation reports.

## 12. Open Questions

- What exact Codex CLI invocation and config override surface should the first real adapter use?
- What exact Claude Code invocation and config override surface should the second real adapter use?
- Which rule file should be canonical when comparing adapters: shared `AGENTS.md`, adapter-native files, or both?
- Should skills be included in MVP if adapter-specific skill materialization requires global user config?
- Should default workspaces be retained for failed runs?
- What minimum task count should unlock non-inconclusive recommendations?
- Should hook-caused file modifications be attributed separately from agent edits in MVP?
- Should Docker be optional from the start or deferred entirely to a second milestone?

## 13. First Implementation Slice

After this design is approved, the first implementation slice should be:

```text
agentlab init
agentlab matrix generate
agentlab run
agentlab report
```

With:

- local YAML tasks
- local runner
- shell adapter
- Codex CLI adapter
- Claude Code adapter
- rules and hooks materializers
- optional skills only if materialization is low-risk
- deterministic eval command
- base health check
- `runs.jsonl`
- `summary.json`
- `report.md`
- small toy example
- smoke tests

The first implementation should stop once the loop is proven:

```text
task x config x agent -> run -> evaluate -> compare -> recommend
```

## 14. Self-Review Notes

- No implementation instructions beyond the first-slice boundary are included.
- MVP scope is intentionally narrower than the full product brief.
- MCP, subagents, commands, and task import are deferred.
- Docker is optional, not required.
- The shell adapter is explicitly labeled as smoke-test infrastructure, not product proof.
- Recommendations are constrained by uncertainty and task quality.
