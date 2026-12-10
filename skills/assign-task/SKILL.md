---
name: assign-task
description: Pick the model (claude, codex, antigravity, local) and the Orca node for a task from live usage and capacity, then dispatch it with the fewest tokens. Use for /assign-task and before handing work to a worker or subagent.
---

# Assign a task

Rules: `~/.claude/skills/orca/FLEET.md`, "Routing" (room, lanes, Claude ≥90%, tokens, node). Dispatch
mechanics: the `orca` skill. The task is the argument, or the work in front of you.

1. **Measure.** One Bash call: `~/.claude/skills/orca/usage.sh; ~/.claude/skills/orca/capacity.sh`,
   plus `orca orchestration worker-list --json` when more than one node fits. Done when each model
   has a room state (normal, `CAP medium`, out) and each node a slot count.
2. **Model.** Put the task in its lane; take the first model with room, else the one with the most.
   Claude out (≥90%): this session dispatches and relays only, and the task's planning or review
   goes to codex (antigravity if codex is out). Done when one model is named with its lane and reading.
3. **Shrink.** Build the input locally: grep, jq or a script cut files and logs to the lines that
   matter; bulk simple text goes through the local model first. Write one self-contained spec (`orca`
   skill, SPECS.md): goal, paths, excerpts, what may change, evidence of done. Done when the spec holds
   nothing the model can skip and names no MCP server or skill the task does not use.
4. **Node.** Apply "Routing", "Node": hard constraints, then idle, then size. Research instead fills
   every node's free slots (CLAUDE.md, "Research fans out"). Done when one node (research: a slot
   plan) is named with its reason.
5. **Dispatch.** `orca orchestration worker-start --on <node> --worktree '<selector>' --agent
   <model> --task-title … --spec-file -`, adding `--model`/`--effort` only for `CAP medium` or an
   effort the user named. A job of a few tool calls stays local: a fresh subagent with a short brief
   (`model`, and `effort: "medium"` under the cap), or the local model. Done when the dispatch id or
   the subagent is running.
6. **Report** one line per task: `task → model @ node: lane, reading, node reason`.
