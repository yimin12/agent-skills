#!/usr/bin/env bash
# Print each Orca node's live spare capacity and its free research-worker slots.
# slots = min(floor((available GB - reserve GB) / 2), floor(cores - 1-min load - reserve cores))
# Reserves keep room for the node's priority work (FLEET.md, "Research across all nodes").
# Usage: capacity.sh [node ...]   (default: every node below)
set -u

NODES=${*:-"ubuntu-5090 orca02 macmini orca01 windows-5080"}
GB_PER_WORKER=2
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

reserve() { # node -> "reserve_GB reserve_cores"
  case $1 in
    ubuntu-5090) echo "16 8" ;; # GPU jobs (inference, generation) keep host RAM and cores
    macmini)     echo "4 2"  ;; # browser tests; the k3s Lima VM is already out of "available"
    *)           echo "1 0"  ;;
  esac
}

LINUX='export PATH=$HOME/.npm-global/bin:$HOME/.local/bin:$PATH
echo "$(nproc) $(awk "/MemAvailable/{printf \"%.1f\", \$2/1048576}" /proc/meminfo) $(cut -d" " -f1 /proc/loadavg) $(for a in claude codex; do command -v $a >/dev/null && printf "%s," $a; done)"'
MAC='export PATH=$HOME/.local/bin:/opt/homebrew/bin:$PATH
ps=$(sysctl -n hw.pagesize)
avail=$(vm_stat | awk -v ps=$ps "/Pages (free|inactive|speculative)/{gsub(\"\\\\.\",\"\",\$NF); s+=\$NF} END{printf \"%.1f\", s*ps/1073741824}")
echo "$(sysctl -n hw.ncpu) $avail $(sysctl -n vm.loadavg | awk "{print \$2}") $(for a in claude codex; do command -v $a >/dev/null && printf "%s," $a; done)"'

probe() {
  local n=$1 out
  case $n in
    windows-5080)
      # Windows win-station: reachability only; its worker setup is unverified (FLEET.md).
      if ssh -o ConnectTimeout=5 -o BatchMode=yes "$n" exit >/dev/null 2>&1; then
        echo "$n online - - - - check-manually"
      else
        echo "$n offline - - - - 0"
      fi > "$tmp/$n"; return ;;
    macmini) out=$(ssh -o ConnectTimeout=5 -o BatchMode=yes "$n" "$MAC" 2>/dev/null) ;;
    *)       out=$(ssh -o ConnectTimeout=5 -o BatchMode=yes "$n" "$LINUX" 2>/dev/null) ;;
  esac
  if [ -z "$out" ]; then echo "$n offline - - - - 0" > "$tmp/$n"; return; fi
  set -- $out
  local cores=$1 avail=$2 load=$3 agents=${4:-none}
  set -- $(reserve "$n")
  local slots
  slots=$(awk -v c="$cores" -v a="$avail" -v l="$load" -v rg="$1" -v rc="$2" -v g=$GB_PER_WORKER \
    'BEGIN{m=int((a-rg)/g); k=int(c-l-rc); s=(m<k?m:k); print (s<0?0:s)}')
  echo "$n online $cores $avail $load ${agents%,} $slots" > "$tmp/$n"
}

for n in $NODES; do probe "$n" & done
wait
{
  echo "NODE STATE CORES AVAIL_GB LOAD1 AGENTS SLOTS"
  for n in $NODES; do cat "$tmp/$n"; done
} | column -t
