---
name: orca
description: Coordinate work through Orca from this Mac - dispatch jobs to the Claude and Codex agents on the homelab nodes (orca01, orca02, Mac mini, ubuntu-5090) and follow them to a result, fan research out across every node, or park work as Orca tasks with numbered steps and checkable acceptance criteria for a person or a later session (logins, decisions, hands-on steps). Use when the user says "让 orca 做…", "派给 orca", "orca 团队", asks to run work on orca01/orca02 or what the orca agents are doing, asks to create an Orca task or turn something into a task/todo for later, or invokes /orca.
---

# Orca

Two workflows that share one rule set for writing task specs ([SPECS.md](SPECS.md)):

- **Dispatch:** a worker on `orca01`/`orca02` does the job now; you coordinate and report.
- **Park:** write tasks into an Orca Run for a person or a later session; nothing starts.

Executable: `$ORCA_CLI_COMMAND` if set, otherwise `orca`. Before the first command in a session load
the version-matched guides once: `orca skills get orchestration` (and `orca skills get orca-cli` for
terminal or worktree work). They override this file where they disagree.

## Dispatch to the servers

1. **Pick the server:** `orca02` (8 cores, 16G) by default; `orca01` for light jobs or when the job
   needs `/srv/reports` (TrueNAS `tank/reports`). Research instead fills every node's free slots
   (`capacity.sh`; FLEET.md, "Research across all nodes"). Details and workspace selectors: [FLEET.md](FLEET.md).
2. **Health check** after a gap or an errored worker (command in FLEET.md).
3. **Write a self-contained spec** (SPECS.md): goal, where to work, what it may change, what it must
   not touch, and the evidence that proves it is done. Workers cannot see this conversation.
4. **Start it**, then end your turn; start every independent job before ending it:

   ```bash
   orca orchestration worker-start --on orca02 \
     --worktree 'id:<exact remote selector>' --agent claude \
     --task-title "<short title>" --spec-file - <<'SPEC'
   <spec>
   SPEC
   ```

   Agent and node: the `assign-task` skill (FLEET.md, "Routing"); add `--model`/`--effort` only when
   the user names one or `usage.sh` prints `CAP medium` for that agent (FLEET.md, "Usage budget").
5. **When Orca wakes you:** `worker_done` → summarize outcome and evidence, don't rerun its checks
   unless something is missing. A question → answer with `orca orchestration reply` if the task or the
   user's instructions settle it, otherwise ask the user. An escalation → `worker-read --dispatch <id>`,
   then steer, stop and retry, or tell the user. Never poll or run watch loops.

## Park work as tasks

1. Do whatever you can yourself first; park only what needs a person, a decision, or a later run.
   Never park a step just because it is tedious.
2. One task = one outcome that can be accepted on its own. Prefix the title `[人工]` (needs the
   person), `[决策]` (needs their choice) or `[Agent]` (can run unattended).
3. Create the Run, then each task with a spec from the SPECS.md template:

   ```bash
   orca orchestration run-create --objective "<goal>" --json
   orca orchestration task-create --task-title "[人工] <outcome>" --spec-file - --json <<'SPEC'
   <spec>
   SPEC
   ```

   `--deps '["<task_id>"]'` only when a task truly cannot start before another.
4. Verify with `orca orchestration task-list --run <run_id> --full --json` (without `--full` the
   spec is not shown). Don't dispatch `[人工]`/`[决策]` tasks.
5. Tell the user the Run ID, the tasks and how to resume; store the Run ID and goal in the session's
   memory directory if there is one. Resuming and closing tasks: SPECS.md.

## Rules

- Never put passwords, tokens or keys in a spec, and never ask a worker to read `~/.homelab` or other
  secret files; name secrets by storage path. A job that needs a credential: stop and ask the user.
- Homelab infrastructure (Proxmox, k3s, TrueNAS, AdGuard, Cloudflare, Tailscale) is not a worker's
  job unless the user assigns it; then copy the relevant rules from the user's CLAUDE.md and
  `~/project/homelab/develop.md` into the spec.
- Destructive or outward-facing steps (deleting data, pushing, publishing, messaging) need the user's
  go-ahead before dispatch.
- Report per task: what was done, evidence, what is still open. Say plainly when a worker failed.
