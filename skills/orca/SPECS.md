# Writing Orca task specs

Used by both workflows: a dispatched worker and a parked task are read by someone with no memory of
this conversation.

## Template

```markdown
## 目标
One sentence: the outcome, and why it matters.

## 为什么现在做不了
What blocks an agent: a login, missing permission, or the person's decision. Omit for dispatched or `[Agent]` work.

## 步骤
1. 【人工】Exact place to go and exact value to set.
2. 【Agent】What to run or change afterwards.

## 边界
Where to work, what may be changed, what must not be touched.

## 验收标准
- [ ] A check with an observable result: the command and the expected output.

## 风险和回滚
What could break, and how to undo it.

## 完成后
What to report, and the status to set.
```

## Rules

- **Self-contained:** full URLs, paths, repo and branch, exact field names.
- **Testable acceptance:** "API 返回 `1.2`" passes; "配置正确" does not. At least one check must look at
  the real system, not just that a file changed. Say whether a non-zero exit is a failure or part of the report.
- **Tests are the worker's exit, not its target:** say that a test judged wrong or impossible to pass means stop and
  report (which test, why, evidence), which counts as done; the worker must not edit existing tests or hard-code
  answers to turn them green.
- **Unverified is labeled:** mark assumptions; never present a guess as fact.
- **No secrets:** name them by storage path. A step that creates a secret says where it must be stored
  and how to enter it without printing it.
- **Project rules:** copy in only those that affect this task (commit, deploy, safety).
- **Decisions come with a recommendation:** options, the cost of each, and which you recommend.
- **Waiting for a process (dispatch specs):** put this in 边界: "等待进程不要用 `pgrep -f <pattern>`
  （会匹配到等待循环自己的命令行，永远等不完）；改用 `while kill -0 $PID`、`pgrep -f "[x]yz"`，或
  run_in_background 的完成通知。" On 2026-12-09 four workers hung on this, one for 32 days.

## Picking up parked tasks

```bash
orca orchestration run-use --id <run_id> --json
orca orchestration task-list --run <run_id> --full --json
orca orchestration task-update --id <task_id> --status <status> --result "<evidence>" --run <run_id> --json
```

Mark a task done only after running its acceptance checks, with the evidence in `--result`. If
`task-update` rejects a status, read its error for the valid values instead of guessing.
