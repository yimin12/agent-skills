# agent-skills

所有机器共用的 agent skill 和脚本。每台机器都装同一套，不按节点区分。

| 路径 | 内容 |
|---|---|
| `skills/` | 自己写的和改过的 skill，以这里为准 |
| `skills.json` | 清单：链接到哪些 agent（`targets`），只给部分 agent 的（`only`），第三方 skill 的来源、固定的 commit 和 tree hash（`vendor`），以及停用的名字和原因（`off`） |
| `bin/` | 链接到 `~/.local/bin` 的脚本（`skills.json` 的 `bin`） |
| `install.py` | 拉取、链接、归档；用法写在文件开头 |

## 链接到哪里

| agent | skill 目录 | 条件 |
|---|---|---|
| Claude Code | `~/.claude/skills` | 有 `~/.claude` |
| Codex | `~/.agents/skills` | 有 `~/.codex` |
| Gemini / Antigravity | `~/.gemini/skills` | 有 `~/.gemini` |

- `install.py` 只管清单里出现的名字。清单外的条目原样保留，包括 Orca 自带的 `orca-cli`、`orchestration`、`orca-computer-use`，以及 Claude app 同步的 `synced/`。
- 挡路的条目和 `off` 里的名字会移到 `~/.agent-skills-archive/<日期>/`，不会删除。
- 第三方 skill 下载到 `~/.cache/agent-skills/vendor/`。tree hash 对不上就不链接，缓存被改过会重新下载。

## 机器

- **笔记本：** `~/agent-skills` 是编辑用的 checkout，改完运行 `python3 install.py`，然后 commit 并 push。
- **节点**（orca01、orca02、Mac mini、ubuntu-5090）：用只读机器账号 `skills-reader` 克隆，每台一个 token（`secret/homelab/agent-skills-reader`）。每 15 分钟运行一次 `install.py --pull`（Linux 用 systemd user timer `agent-skills.timer`，macOS 用 launchd `org.example.agent-skills`，日志在 `~/Library/Logs/agent-skills.log`）。节点上的 checkout 设了 `agent-skills.mirror=true`：本地改动先存成 `~/.cache/agent-skills/local-edits-*.patch`，再还原。
- **新机器：** 运行 homelab 仓库的 `scripts/setup_agent_skills.py <节点>`（develop.md 19.6）。Windows 暂不支持（需要开发者模式才能建符号链接）。

## 常用操作

- **改 skill：** 编辑 `skills/<名字>/`，然后 commit 并 push。节点 15 分钟内更新。
- **加第三方 skill：** 在 `vendor` 里写上 `repo`、`path`、`commit`，以及该目录的 `tree`（`git rev-parse <commit>:<path>`）。
- **停用：** 把名字移到 `off`，写明原因。各机器下次运行时会归档它。
- **恢复：** 从 `off` 中删掉这个名字，再把它放回 `skills/` 或 `vendor`。旧副本在 `~/.agent-skills-archive/`。
