#!/usr/bin/env bash
# Usage limits per agent and window, from Prometheus through the dashboard pod (laptop only, needs
# kubectl), and whether the effort cap applies: 80% or more in any window caps that agent's
# dispatches at medium effort (FLEET.md, "Usage budget"). No reading at all counts as capped.
# `usage.sh --claude-reset` records that the user says Claude's limit has reset: until a reading newer
# than that arrives, Claude counts as 0%.
set -uo pipefail
OVERRIDE="$HOME/.claude/state/claude-reset"
if [ "${1:-}" = "--claude-reset" ]; then
  date +%s > "$OVERRIDE"
  echo "recorded: the user says Claude's limit reset at $(date '+%m-%d %H:%M')"
  exit 0
fi
override_ts=$(cat "$OVERRIDE" 2>/dev/null || echo 0)
offset=$(python3 -c 'import time; print(time.localtime().tm_gmtoff)')
out=$({ echo "OVERRIDE_TS = float(${override_ts:-0}); LOCAL_OFFSET = ${offset:-0}"; cat <<'EOF'; } | kubectl -n dashboard exec -i deploy/dashboard -- python3 -W ignore - 2>/dev/null
import sys, time
sys.path.insert(0, "/app/backend")
import sources

hm = lambda ts: time.strftime("%m-%d %H:%M", time.gmtime(ts + LOCAL_OFFSET))  # the pod runs in UTC
rows, seen = {}, {}
for r in sources.prom("ai_usage_limit_used_percent"):
    m = r["metric"]
    rows.setdefault((m.get("tool", "?"), m.get("node", "-")), {})[m.get("window", "?")] = round(float(r["value"][1]))
for r in sources.prom("ai_usage_limit_observed_timestamp_seconds"):
    m = r["metric"]
    seen[(m.get("tool", "?"), m.get("node", "-"))] = float(r["value"][1])
for (tool, node), windows in sorted(rows.items()):
    shown = " ".join(f"{w}={p}%" for w, p in sorted(windows.items()))
    observed = seen.get((tool, node), 0)
    if tool == "claude" and OVERRIDE_TS > observed:
        print(f"{tool:7}{node:12}{'reset by user ' + hm(OVERRIDE_TS):26}no cap (reading {shown} from {hm(observed)} predates it)")
        continue
    cap = "CAP medium" if max(windows.values()) >= 80 else "no cap"
    note = ""
    if tool == "claude" and OVERRIDE_TS and max(windows.values()) >= 80:
        note = f"  (newer reading than the user's reset {hm(OVERRIDE_TS)}: tell the user)"
    print(f"{tool:7}{node:12}{shown:24}{cap}{note}")
EOF
)
if [ -z "$out" ]; then
  echo "no usage reading: treat every agent as capped (medium effort)"
  exit 1
fi
echo "$out"
