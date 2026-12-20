# agentlab

Local-first ablation lab for evaluating coding-agent harness configuration on private repo tasks.

`agentlab` is an MVP CLI that compares how rules, hooks, and later skills affect shell/Codex/Claude Code outcomes on a user's own repository and task set.

## 기본 테스트를 모두 통과한 할인 코드의 오류

[경계값 실험 코드](https://github.com/hskim-solv/agentlab/blob/p4/acceptance-gap/examples/spec-gap/check_boundaries.py) · `p4/acceptance-gap` 브랜치에서 Python 3.10+, Bash, pytest로 재현할 수 있습니다.

```bash
git switch p4/acceptance-gap
python examples/spec-gap/check_boundaries.py
```

| 구현 | 기본 검사 | 기존 요구사항 | 0%와 100% 추가 검사 |
|---|---:|---:|---:|
| 계산만 구현 | 1/1 | 1/4 | 2/2 |
| 전체 조건 구현 | 1/1 | 4/4 | 2/2 |
| 양 끝값도 거부하도록 수정 | 1/1 | 4/4 | 0/2 |

할인율이 범위를 벗어난 경우만 검사하면 양 끝값까지 거부하는 결함이 남습니다. 반대로 경계값만으로는 반올림 누락을 잡지 못합니다. AI 도구로 작성·실행한 실험으로, 고정된 셸 스크립트와 의도적으로 만든 결함을 사용합니다. 모델 간 우열은 평가하지 않습니다.

## Current Scope

- Private, repo-local experiments
- Codex CLI and Claude Code as first real adapters
- Deterministic evaluation commands before subjective judging
- Decision-oriented reports: keep, revise, remove, selectively enable, or inconclusive

## Design

The current design spec is in:

- `docs/superpowers/specs/2026-06-09-agentlab-design.md`

## Local Smoke Example

The first example uses the shell adapter so it can run without external coding-agent credentials.

```bash
PYTHONPATH=src pytest -q
PYTHONPATH=src pytest tests/test_example_smoke.py -q
```

The smoke test copies `examples/simple`, initializes the copied repo, fills in `BASE_COMMIT`, runs `agentlab run`, and verifies `results/simple-ablation/report.md`.

If the package is not installed, prefix direct `python3 -m agentlab ...` commands with `PYTHONPATH=src`.

## Live Adapter Checks

Codex CLI and Claude Code adapters are unit-tested by command construction. Credentialed live smoke checks are documented in `docs/superpowers/plans/live-adapter-smoke.md`.
