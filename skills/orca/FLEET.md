# Orca fleet

Live state beats this file: `usage.sh` (models), `capacity.sh` (nodes), `orca orchestration worker-list --json` (busy).

## Nodes

| `--on` | SSH · IP | CPU · RAM | +W/thread¹ | Priority work | Agents |
|---|---|---|---|---|---|
| `orca01` | `orca01` · .63, VM on pve01 | i7-10700, 4 vCPU · 5G | 5.0 | `/srv/reports`, merges | claude codex agy |
| `orca02` | `orca02` · .64, VM on pve02 | i9-12900HK, 8 vCPU · 16G | 3.0 | builds, tests, long jobs | claude codex agy |
| `192.168.10.23` | `macmini` (`user`) | M4 Pro 12c · 24G (8G k3s VM) | 2.9 | browser tests | claude codex agy |
| `ubuntu-5090` | `ubuntu-5090` · .61 (`user`) | 9950X 32t · 121G · 4070 Ti S | 5.9 | GPU jobs | claude codex agy |
| `windows-5080` | `windows-5080` = win-station · .41 | ? | high | often off | codex agy |

¹ Extra watts per fully busy thread (`span ÷ threads`, dashboard `backend/power.py` PROFILES). All but
windows-5080 run 24/7, so only this extra draw counts; waking windows-5080 adds 55 W idle.

- pve01 is short on memory: outside research prefer orca02 unless the job needs `/srv/reports` or the
  user names a node.
- orca01/orca02 mount the Obsidian vault at `/srv/vault` (https://obsidian.dev.example.com, ~1 min
  lag). Agents write under `40 AI 产出/` only (reports: `40 AI 产出/研究报告/`).
- Skills: the same set on every node and agent, from the agent-skills repo (Forgejo, pulled every
  15 min; its README). The Agent Reach CLI is on orca01, orca02, Mac mini only, so platform-only
  sources (Xiaohongshu, Bilibili…) go there.
- The laptop coordinates. Work needing kubectl, Vault or `~/.homelab` stays there.

## Routing

User rule 2026-12-10. Plans: Claude $100, Codex (ChatGPT Pro), Gemini AI Pro (`antigravity` = `agy`).
Claude is the dispatcher. Steps: the `assign-task` skill.

**Room** (`usage.sh`, worst window):

| Model | normal | `CAP medium` | out |
|---|---|---|---|
| claude | <80% | 80–89% | ≥90% |
| codex (per node) | <80% | 80–99% | 100%, or a worker stopped on its limit |
| antigravity | no reading | — | a worker stopped on a quota error (~5 h) |

**Lanes:** the first model with room; if none, the one with the most room.

| Work | First | Then |
|---|---|---|
| research, RSI loops | codex | antigravity (RSI backup), claude |
| fixes, maintenance, ops | claude | codex, antigravity |
| short fixed-shape text (labels, fields, yes/no) | local qwen3.5 (CLAUDE.md) | haiku |
| planning, review, decisions | the Claude session | codex worker, antigravity |

**Claude ≥90%:** no claude workers or subagents. The session only dispatches and relays; planning,
review and go/no-go go to a codex worker (antigravity if codex is out) whose report gives the decision
and its evidence. Outward-facing steps still wait for the user.

**Tokens first:** filter locally before any model call (grep, jq, scripts, the local model for bulk
simple text). Send paths and the needed excerpts, never whole files or logs. One self-contained spec.
No MCP servers or skills the task does not use.

**Node:**
1. Must: online, has the agent, a free slot (`capacity.sh`), codex room on that node. Hard
   constraints win: GPU → ubuntu-5090, browser → Mac mini, `/srv/reports` → orca01.
2. Prefer idle: no running worker (`worker-list`), then lower load1.
3. By size. Long or heavy local compute (builds, backtests, data jobs) → lowest +W/thread with room:
   Mac mini, orca02, orca01, ubuntu-5090; never wake windows-5080 for it. Short or urgent → most free
   CPU+RAM (most slots, usually ubuntu-5090). Agent-only work (the model runs remotely) barely loads
   the node: pick by slots and idleness.
4. Research spreads over every node with slots instead (next sections).

## Usage budget

- `~/.claude/skills/orca/usage.sh` (laptop, kubectl, ~2 s): each model's limit per window (Claude:
  the account's week; Codex: per node, 5h and week), `CAP medium` at ≥80%. Exit 1 = no reading:
  treat every model as capped.
- `CAP medium`: orca takes `--effort` only with `--model`. Claude: `--model claude-opus-5-5 --effort
  medium`. Codex runs `gpt-6.2-sol` at low effort by default (under the cap); add `--model
  gpt-6.2-sol --effort medium` only to raise one. Subagents: `effort: "medium"`. The cap binds at
  dispatch; an effort the user names wins.
- The user says Claude reset before the metric shows it: `usage.sh --claude-reset`. Until a newer
  reading, Claude shows `reset by user`; a newer reading still ≥80% is flagged: tell the user.

## Research across all nodes

- **Slots:** `capacity.sh` (~5 s) = `min(⌊(avail GB − reserve) ÷ 2⌋, ⌊cores − load1 − reserve
  cores⌋)`. Reserves: ubuntu-5090 16G + 8 cores (GPU), Mac mini 4G + 2 cores (browser), others 1G.
  Re-run before each refill. Idle 2026-12-09: ubuntu-5090 23, orca02 3, Mac mini 2, orca01 1.
- **Results:** the Mac mini and ubuntu-5090 have no `/srv`. Workers there write
  `~/scratch/research/<run>/<part>.md` (`mkdir -p`; not under the Mac mini's `~/Documents`, which SSH
  cannot read) and name it in `worker_done`. Copy from the laptop: `scp -3 <node>:scratch/research/<run>/<part>.md
  orca01:/srv/reports/研究报告/<run>/` (nodes don't SSH to each other). Tar from a Mac with
  `COPYFILE_DISABLE=1`.
- Workers on one node share its folder: one output file per part.

## Workspaces

Exact selectors (refresh: `orca worktree ps --environment <node> --json`):
- orca01 `id:<workspace-id>::/home/debian/projects`
- orca02 `id:<workspace-id>::/home/debian/projects`
- Mac mini `id:<workspace-id>::/Users/user/Documents/projects`
- ubuntu-5090 `id:<workspace-id>::/home/user/projects`
- windows-5080 `id:<workspace-id>::C:\Users\user\projects`

Remote `current`/`new-child` are invalid. Code work: clone under `~/projects/<name>`, `orca repo add
--environment <node> --path <abs> --json` once, then per job `--worktree new-top-level --repo
id:<repo id> --name <short>`. Nodes have no GitHub/Forgejo credentials: ship code as a `git bundle`,
fetch the branch back over ssh, push from the laptop (2026-12-10).

## Agents: logins and quirks

- Test: `claude -p "reply with OK"`, `codex exec --skip-git-repo-check "reply with OK"`,
  `agy -p "reply with OK"`. `capacity.sh` AGENTS shows installed only.
- **claude:** an expired login is the user's to fix (Orca terminal on that node: `claude`, `/login`).
  Never copy `~/.claude/.credentials.json` (the refresh token rotates). Every node has
  `"skipDangerousModePermissionPrompt": true`. Mac mini over SSH says "Not logged in" (GUI keychain);
  through Orca it works.
- **codex:** `codex login --device-auth`, the user approves in Chrome. Pin no model in
  `~/.codex/config.toml` (a ChatGPT login rejects `gpt-5.3-codex`).
- **antigravity:** `agy` 1.5.27, official installer (sha512-checked, `~/.local/bin`). Login: `agy` in
  tmux, Google OAuth; the user opens the URL and pastes the code (Mac mini tmux:
  `/opt/homebrew/bin/tmux`). Token `~/.gemini/antigravity-cli/antigravity-oauth-token` (0600), fine
  over SSH. Gemini CLI is dead for personal logins: never dispatch `gemini`.
- **windows-5080:** SSH shell is cmd.exe: `powershell -NoProfile -EncodedCommand <UTF-16LE base64>`.
  `agy` is `%LOCALAPPDATA%\agy\bin\agy.exe`, reached via `%APPDATA%\npm\agy.ps1`.
- **Laptop off the home LAN:** only orca01/orca02 answer; Orca cannot reach the rest. SSH to them
  with `ssh -J orca01 <node>` (2026-12-10).

## Health check

After a gap or an errored worker:

```bash
for h in orca01 orca02; do echo "== $h"; ssh $h 'export PATH=$HOME/.npm-global/bin:$HOME/.local/bin:$PATH
  for c in "claude -p" "codex exec --skip-git-repo-check" "agy -p"; do timeout 60 $c "reply with OK" 2>&1 | tail -1; done
  uptime; df -h ~ | tail -1'; done
orca environment list --json
```

**`agent_prompt_blocked`:** a one-time Claude Code menu came before the spec. `worker-show --dispatch
<id> --full --json` gives `handle`; read with `orca terminal read --environment <node> --terminal
<handle> --screen --json`; answer with `orca terminal send … --text "<n>"`, then `… --enter`. Pick the
option that keeps current behaviour ("Not now", "No"), stop the dispatch and start it again. Ask the
user if the menu needs a real decision.

## Status

```bash
orca orchestration worker-list --json
orca orchestration run-list --json
orca worktree ps --environment <node> --json
```

A finished worker on a paired server refuses `send`: start new work with `worker-start --on <node>`.
