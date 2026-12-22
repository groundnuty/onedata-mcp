#!/usr/bin/env bash
# Phase B's run queue (design/23, "Phase B"; design/22, "Validation plan"), for any round.
#
# A round measures configs on an improved server: this checkout's own onedata_mcp/, run in process,
# with no server checkout. The round's runs are its plan file's, benchmark/k2val/phaseb_rounds/
# round-<N>.toml (read through phaseb_plan.py): the lanes, the order, each run's configs, scenarios
# and K. A round's PPAM runs are PPAM's 18 scenarios at K=8, one run per config, run id
# ppam-b<N>-<config>; its other runs (design/22's validation runs, the targeted runs of an
# accommodation batch) have the ids its plan gives them. Round 1's plan reproduces round 1's queue.
#
# A plan may be named instead of numbered: phase C's is `c` (round-c.toml, `phase = "C"`): PPAM's
# own models on the mature server, in process like a round, run ids ppam-c-<config>
# (`make k2val-phasec-queue`). Its (b) arm, on PPAM's snapshot through a server checkout, is not
# a run this queue can make: it blanks the server checkout and checks every record for none.
#
#   benchmark/k2val/phaseb_queue.sh [--round N|<name>] [--lane <id>] [--dry-run]
#   (or `make k2val-phaseb-queue [PHASEB_ROUND=N] [K2VAL_QUEUE_LANE=<id>] [K2VAL_QUEUE_DRY_RUN=1]`)
#
# The round is --round, else $PHASEB_ROUND, else 1: round 1's commands are unchanged. The lanes of
# one stage run side by side, since their config sets are disjoint; a later stage runs after them.
# With no --lane, the lanes the plan starts together run at once; the others are started by hand,
# when their models are served or the earlier runs are done.
#
# WHY NO TWO RUNS OF ONE CONFIG OVERLAP (a config's space is shared by all its runs, in every round):
#   1. a lane runs one run at a time;
#   2. each config is in exactly one lane of stage 1, once, so stage 1's lanes can run side by side
#      (`phaseb_plan.py check` asserts it of a plan);
#   3. every run holds a flock on each of its configs (and on its run id) for its whole length,
#      taken in sorted order, so two runs that share a config or a run id (a later stage's runs,
#      a lane started twice, a stage 2 lane started early, another round's run of that config) take
#      turns whatever order the lanes were started in. A run that has to wait says so. The locks
#      are one directory for every round.
#   The dry-run lists the lanes in the plan's order, stage 1 first; a later stage after the earlier
#   ones is the order that never waits.
#
# Run it from the harness's checkout (the one whose panel config holds the configs), in a session
# that outlives the terminal (tmux). It starts nothing else and stops nothing.
#
# Environment:
#   PHASEB_ROUND      the round (default 1); --round overrides it
#   PHASEB_PYTHON     the Python that reads the plan (default python3; 3.11+, standard library only)
#   PHASEB_COMMIT     required for a real run: the harness commit this round runs at. HEAD must
#                     be it, the tracked files unchanged, no untracked file under onedata_mcp/,
#                     and onedata_mcp/ the tree the round is defined on (SERVER_TREE below).
#                     The first run writes it to $K2VAL_ROOT/ppam-queue/phaseb-round-<N>.commit:
#                     every later run, lane and start must be at it too, or at a harness-only
#                     change from it: a commit that descends from it with onedata_mcp/ and the
#                     dependencies (pyproject.toml, uv.lock, .python-version) unchanged, such as a
#                     harness fix the round's runs resume from (one server per round; delete the
#                     file to start the round again at another). The file is never rewritten:
#                     each run is given the pinned commit (`run --harness-base`), checks that its
#                     harness is that commit or such a change, and records which in run.json
#                     (each pass's `harness_change`); `make k2val-phaseb-check` checks it again.
#   PHASEB_SERVER_TREE  the tree object of onedata_mcp/ the round is defined on (default: the
#                     plan's `server_tree`; a plan that has none yet, because the server it
#                     measures is not merged, makes a real run refuse until this or the plan names
#                     it). Set it to run a round on another server on purpose: the round then
#                     measures that server, and its report must say so (`make k2val-phaseb-report`
#                     reads the same tree, or PHASEB_TREES).
#   VALFED_HOME       required: the validation federation's home (HOLD, tls/, evidence/)
#   PHASEB_SKIP       configs not served when the queue runs (comma-separated): left out of every
#                     lane and batch; a batch left with no config is dropped. A later start with
#                     them served resumes each run (it takes the trials not yet recorded).
#   PHASEB_TRANSFERS_BIELIK  round 1's plan only: 1 (default): transfers-k8 also on bielik, a panel
#                     config since #76 (design/22: "bielik too if it is a panel config by then");
#                     0: the eight
#   K2VAL_CONFIG      the panel config (default benchmark/k2val/k2val.valfed.toml)
#   K2VAL_ROOT        the artefact root (default $VALFED_HOME/evidence/k2val)
#   K2VAL_FEDERATION_GATE, K2VAL_MAX_LOAD5  the gate's two options (design/10, "A degraded
#                     federation"), passed to every run; unset: off
#
# The improved server is the harness's own code in process: `server_under_test` stays null in
# run.json, and the run records `harness` (commit, dirty) and `in_process_server` (commit, the
# tree object of onedata_mcp/, dirty). The queue empties K2VAL_SERVER_CHECKOUT and
# K2VAL_SERVER_PYTHON on every make line, refuses a panel config with a [server] table, and reads
# each run's run.json (`make k2val-phaseb-check`): before a resume, every pass in process, clean,
# on SERVER_TREE, and at the pinned commit or at a recorded harness-only change from it (a harness
# fix between a run and its resume does not strand it); after every run, the last pass at the
# commit too.
#
# The locks cover only runs this queue starts: a run started by hand, or by another checkout's
# queue, holds none. Before starting a lane, check that no other run of its configs is live.
#
# Before each run: waits while $VALFED_HOME/HOLD exists (polled every 60 s). A run whose directory
# already holds a run.json is resumed (K2VAL_RESUME=1). A CLI config (agy-gemini-low) is scanned
# first, against this checkout's server; the run itself skips it unless that scan is clean. A
# failed run is logged and the lane goes on. Logs: $K2VAL_ROOT/ppam-queue/<run id>.log, and one
# line per run on stdout. A lane with PENDING lines (runs its plan has not written down yet) says
# so in the dry run and at the start of the lane; they are not in the queue.
set -u -o pipefail

HERE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
PY=${PHASEB_PYTHON:-python3}

ROUND=${PHASEB_ROUND:-1}
LANE="" DRY=0
while [ $# -gt 0 ]; do
  case $1 in
    --round) [ $# -ge 2 ] || { echo "--round needs a number" >&2; exit 2; }; ROUND=$2; shift 2 ;;
    --lane) [ $# -ge 2 ] || { echo "--lane needs a lane id" >&2; exit 2; }; LANE=$2; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
# A round is a number, or a named plan's name (lower case, a letter first: `c`).
if [[ $ROUND =~ ^[0-9]+$ ]]; then
  ROUND=$((10#$ROUND))
elif ! [[ $ROUND =~ ^[a-z][a-z0-9]*(-[a-z0-9]+)*$ ]]; then
  echo "the round must be a number or a plan's name, not '$ROUND'" >&2
  exit 2
fi

command -v "$PY" >/dev/null || { echo "$PY is needed to read the round's plan (3.11+): set PHASEB_PYTHON" >&2; exit 2; }
plan() { "$PY" "$HERE/phaseb_plan.py" "$@"; }

# The round's plan: its lanes (id|stage|title), the lanes a bare start runs together, its server,
# and what the dry run calls it (phase B unless its plan says another).
LANE_ROWS=$(plan lanes "$ROUND") || exit 2
TOGETHER=$(plan together "$ROUND") || exit 2
PLAN_TREE=$(plan tree "$ROUND") || exit 2
PHASE=$(plan phase "$ROUND") || exit 2

mapfile -t LANE_LIST < <(while IFS='|' read -r id _; do printf '%s\n' "$id"; done <<<"$LANE_ROWS")
read -ra TOGETHER_LIST <<<"$TOGETHER"

lane_stage() { local id stage title; while IFS='|' read -r id stage title; do [ "$id" = "$1" ] && echo "$stage"; done <<<"$LANE_ROWS"; }
lane_title() { local id stage title; while IFS='|' read -r id stage title; do [ "$id" = "$1" ] && echo "$title"; done <<<"$LANE_ROWS"; }

join_with() {  # <word> <items...>: "a", "a <word> b", "a, b <word> c"
  local word=$1 n=$(($# - 1)) i=0 out="" x
  shift
  for x in "$@"; do
    i=$((i + 1))
    if [ $i -eq 1 ]; then out=$x; elif [ $i -eq "$n" ]; then out="$out $word $x"; else out="$out, $x"; fi
  done
  printf '%s' "$out"
}

if [ -n "$LANE" ]; then
  found=0
  for l in "${LANE_LIST[@]}"; do [ "$l" = "$LANE" ] && found=1; done
  [ $found = 1 ] || { echo "--lane must be $(join_with or "${LANE_LIST[@]}")" >&2; exit 2; }
fi
: "${VALFED_HOME:?set VALFED_HOME}"
# The improved server is no server checkout. The Makefile reads these two from the environment
# (`?=`), so a value left over from phase A would turn a phase B run into a baseline run.
if [ -n "${K2VAL_SERVER_CHECKOUT:-}" ] || [ -n "${K2VAL_SERVER_PYTHON:-}" ]; then
  echo "K2VAL_SERVER_CHECKOUT / K2VAL_SERVER_PYTHON are set: round $ROUND's server is this checkout's own" >&2
  echo "code, in process. Unset them." >&2
  exit 2
fi
CONFIG=${K2VAL_CONFIG:-benchmark/k2val/k2val.valfed.toml}
ROOT=${K2VAL_ROOT:-$VALFED_HOME/evidence/k2val}
LOGS=$ROOT/ppam-queue
LOCKS=$LOGS/locks
PIN=$LOGS/phaseb-round-$ROUND.commit

# The tree object of onedata_mcp/ the round is defined on: its plan's (round 1: f4d6b58's, batches
# 2 and 3). A commit the plan is itself in cannot name itself, so the server is pinned by its tree,
# and the operator names the commit (PHASEB_COMMIT).
SERVER_TREE=${PHASEB_SERVER_TREE:-$PLAN_TREE}

CLI_CONFIGS=" agy-gemini-low "

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

skipped() { case ",${PHASEB_SKIP:-}," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }

served() {  # <comma list>: the list without the configs in PHASEB_SKIP
  local out="" c
  local -a cs
  IFS=, read -ra cs <<<"$1"
  for c in "${cs[@]}"; do skipped "$c" || out=${out:+$out,}$c; done
  printf '%s' "$out"
}

count_items() { local -a parts; IFS=, read -ra parts <<<"$1"; echo ${#parts[@]}; }

trials_of() {  # <configs> <scenarios> <k>: PPAM is the 18 scenarios
  local n_s
  if [ "$2" = PPAM ]; then n_s=18; else n_s=$(count_items "$2"); fi
  echo $(($(count_items "$1") * n_s * $3))
}

hours() {  # <seconds>: to a tenth of an hour
  local t=$(((${1} * 10 + 1800) / 3600))
  printf '%d.%d' $((t / 10)) $((t % 10))
}

lock_names() {  # <run id> <configs>: a run's locks, sorted (a deadlock needs a cycle, and the order has none)
  local -a cs
  IFS=, read -ra cs <<<"$2"
  printf '%s\n' "${cs[@]}" "run-$1" | LC_ALL=C sort
}

lane_records() {  # <lane>: "<run id>|<configs>|<scenarios>|<K>|<rough seconds>", the unserved left out
  local out rec rid configs scen k est
  out=$(plan records "$ROUND" "$1") || exit 2
  while IFS= read -r rec; do
    [ -n "$rec" ] || continue
    IFS='|' read -r rid configs scen k est <<<"$rec"
    configs=$(served "$configs")
    [ -n "$configs" ] || continue
    printf '%s|%s|%s|%s|%s\n' "$rid" "$configs" "$scen" "$k" "$est"
  done <<<"$out"
}

load_lane() {  # <lane>: RECS = its records
  local line
  RECS=()
  while IFS= read -r line; do RECS+=("$line"); done < <(lane_records "$1")
}

pending_of() {  # <lane>: the text of what its plan has not written down yet, one per line
  plan pending "$ROUND" "$1" || exit 2
}

build_args() {  # <run id> <configs> <scenarios> <k>: ARGS = the make k2val arguments
  ARGS=(K2VAL_CONFIG="$CONFIG" K2VAL_MODELS="$2" K2VAL_SCENARIOS="$3" K2VAL_K="$4" K2VAL_RID="$1"
        K2VAL_ARTEFACT_ROOT="$ROOT" K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON=
        K2VAL_HARNESS_BASE="$(cat "$PIN" 2>/dev/null)")
  [ -f "$ROOT/$1/run.json" ] && ARGS+=(K2VAL_RESUME=1)
  [ -n "${K2VAL_FEDERATION_GATE:-}" ] && ARGS+=(K2VAL_FEDERATION_GATE="$K2VAL_FEDERATION_GATE")
  [ -n "${K2VAL_MAX_LOAD5:-}" ] && ARGS+=(K2VAL_MAX_LOAD5="$K2VAL_MAX_LOAD5")
  return 0
}

cli_configs_of() {  # <configs>: the CLI configs among them
  local c out=""
  local -a cs
  IFS=, read -ra cs <<<"$1"
  for c in "${cs[@]}"; do case $CLI_CONFIGS in *" $c "*) out="$out $c" ;; esac; done
  printf '%s' "${out# }"
}

show_lane() {  # <lane>: the dry run
  local rec rid configs scen k est n secs=0 total=0 runs=0 locks cli stage text
  local -a clis
  load_lane "$1"
  for rec in ${RECS[@]+"${RECS[@]}"}; do
    IFS='|' read -r rid configs scen k est <<<"$rec"
    total=$((total + $(trials_of "$configs" "$scen" "$k"))) secs=$((secs + est)) runs=$((runs + 1))
  done
  stage=$(lane_stage "$1")
  echo "# lane $1 (stage $stage): $(lane_title "$1"): $runs runs, $total trials, about $(hours $secs) h"
  while IFS= read -r text; do
    [ -n "$text" ] && echo "# PENDING, not in the queue: $text"
  done < <(pending_of "$1")
  for rec in ${RECS[@]+"${RECS[@]}"}; do
    IFS='|' read -r rid configs scen k est <<<"$rec"
    n=$(trials_of "$configs" "$scen" "$k")
    locks=$(lock_names "$rid" "$configs" | tr '\n' ' ')
    echo "# run $rid: $n trials, about $(hours "$est") h; locks: ${locks% }"
    build_args "$rid" "$configs" "$scen" "$k"
    read -ra clis <<<"$(cli_configs_of "$configs")"
    for cli in ${clis[@]+"${clis[@]}"}; do
      echo "make k2val-scan K2VAL_CONFIG=$CONFIG K2VAL_MODELS=$cli K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON="
    done
    echo "make k2val ${ARGS[*]}"
  done
}

# --- a real run ------------------------------------------------------------------------------

wait_hold() {
  while [ -e "$VALFED_HOME/HOLD" ]; do
    say "HOLD present: waiting"
    sleep 60
  done
}

refuse() { say "$1: REFUSED, $2"; return 1; }

# The paths a harness-only change leaves alone: the server and its dependencies (run.SERVER_PATHS).
SERVER_PATHS=(onedata_mcp pyproject.toml uv.lock .python-version)

harness_change_problem() {  # <pinned> <head>: nothing when head is a harness-only change from pinned
  local pinned=$1 head=$2 changed
  git rev-parse --verify -q "$pinned^{commit}" >/dev/null || { echo "it is no commit of this checkout"; return; }
  git merge-base --is-ancestor "$pinned" "$head" 2>/dev/null ||
    { echo "HEAD does not descend from it"; return; }
  [ "$(git rev-parse "$pinned:onedata_mcp" 2>/dev/null)" = "$SERVER_TREE" ] ||
    { echo "its onedata_mcp/ is not the round's tree"; return; }
  changed=$(git diff --name-only "$pinned" "$head" -- "${SERVER_PATHS[@]}" | tr '\n' ' ')
  [ -z "$changed" ] || echo "HEAD changes the server: ${changed% }"
}

check_round() {  # <run id>: the harness is at the round's commit (or a harness-only change from it), clean, with the round's server
  local want head tree tmp pinned why
  [ -n "${PHASEB_COMMIT:-}" ] || { refuse "$1" "set PHASEB_COMMIT to the commit this round runs at"; return 1; }
  want=$(git rev-parse --verify -q "$PHASEB_COMMIT^{commit}") ||
    { refuse "$1" "PHASEB_COMMIT=$PHASEB_COMMIT is no commit of this checkout"; return 1; }
  head=$(git rev-parse HEAD 2>/dev/null) || { refuse "$1" "this is no git checkout"; return 1; }
  [ "$head" = "$want" ] ||
    { refuse "$1" "HEAD is ${head:0:12}, not PHASEB_COMMIT ${want:0:12}"; return 1; }
  if [ -n "$(git status --porcelain --untracked-files=no)" ] ||
     [ -n "$(git status --porcelain --untracked-files=all -- onedata_mcp)" ]; then
    refuse "$1" "the harness checkout has changes (tracked files, or untracked ones under onedata_mcp/)"
    return 1
  fi
  [ -n "$SERVER_TREE" ] || {
    refuse "$1" "round $ROUND's plan names no onedata_mcp/ tree yet (its server is not merged): set server_tree in the plan, or PHASEB_SERVER_TREE"
    return 1
  }
  tree=$(git rev-parse HEAD:onedata_mcp 2>/dev/null)
  [ "$tree" = "$SERVER_TREE" ] ||
    { refuse "$1" "onedata_mcp/ is tree ${tree:0:12}, not the round's ${SERVER_TREE:0:12}"; return 1; }
  mkdir -p "$LOGS"
  tmp=$(mktemp "$LOGS/.pin.XXXXXX") || return 1
  printf '%s\n' "$head" >"$tmp"
  if ln "$tmp" "$PIN" 2>/dev/null; then
    say "round $ROUND is pinned to ${head:0:12} ($PIN)"
  else
    pinned=$(cat "$PIN" 2>/dev/null)
    if [ "$pinned" != "$head" ]; then
      why=$(harness_change_problem "$pinned" "$head")
      if [ -n "$why" ]; then
        rm -f "$tmp"
        refuse "$1" "round $ROUND was started at ${pinned:0:12}, and HEAD ${head:0:12} is no harness-only change from it: $why"
        return 1
      fi
      say "$1: round $ROUND is pinned to ${pinned:0:12}; HEAD ${head:0:12} is a harness-only change from it (the same onedata_mcp/ tree and dependencies)"
    fi
  fi
  rm -f "$tmp"
}

check_record() {  # <run id> [commit]: run.json says in process, clean, on the round's tree, at the pin or a harness-only change from it (and the last pass at commit)
  local out rc line
  out=$(make -s k2val-phaseb-check K2VAL_ARTEFACT_ROOT="$ROOT" RID="$1" PHASEB_COMMIT="${2:-}" PHASEB_TREE="$SERVER_TREE" PHASEB_BASE="$(cat "$PIN" 2>/dev/null)" 2>&1)
  rc=$?
  while IFS= read -r line; do [ -n "$line" ] && say "$1: $line"; done <<<"$out"
  return $rc
}

do_run() {  # <run id> <configs> <scenarios> <k>, with the locks held
  local rid=$1 configs=$2 scen=$3 k=$4 cli rc
  local -a clis
  wait_hold
  check_round "$rid" || return 1
  if [ -f "$ROOT/$rid/run.json" ] && ! check_record "$rid"; then
    refuse "$rid" "an earlier pass of this run is not in process on the round's server"
    return 1
  fi
  mkdir -p "$LOGS"
  read -ra clis <<<"$(cli_configs_of "$configs")"
  for cli in ${clis[@]+"${clis[@]}"}; do
    SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" make k2val-scan K2VAL_CONFIG="$CONFIG" \
      K2VAL_MODELS="$cli" K2VAL_ARTEFACT_ROOT="$ROOT" K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON= \
      >>"$LOGS/$rid.log" 2>&1 </dev/null
    say "$rid: scan of $cli exit $? (the run skips $cli unless it is clean)"
  done
  build_args "$rid" "$configs" "$scen" "$k"
  say "$rid: start"
  SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" make k2val "${ARGS[@]}" >>"$LOGS/$rid.log" 2>&1 </dev/null
  rc=$?
  say "$rid: end, exit $rc"
  check_record "$rid" "$(git rev-parse HEAD)" ||
    say "$rid: RECORD MISMATCH: the run is not a round-$ROUND run; do not use it"
  return 0
}

run_one() {  # <run id> <configs> <scenarios> <k>: do_run, holding a flock per config and per run id
  local rid=$1 configs=$2 n fd
  local -a names
  mkdir -p "$LOCKS"
  mapfile -t names < <(lock_names "$rid" "$configs")
  (
    for n in "${names[@]}"; do
      exec {fd}>>"$LOCKS/$n.lock" || exit 1
      if ! flock -n "$fd"; then
        say "$rid: waiting, another run holds $n"
        flock "$fd"
      fi
    done
    do_run "$@"
  )
}

lane() {  # <lane>
  local rec rid configs scen k est text
  while IFS= read -r text; do
    [ -n "$text" ] && say "lane $1: PENDING, not in the queue: $text"
  done < <(pending_of "$1")
  load_lane "$1"
  for rec in ${RECS[@]+"${RECS[@]}"}; do
    IFS='|' read -r rid configs scen k est <<<"$rec"
    run_one "$rid" "$configs" "$scen" "$k"
  done
}

preflight() {
  command -v flock >/dev/null || { echo "flock is needed (util-linux): the runs take a lock per config" >&2; return 1; }
  [ -f "$CONFIG" ] || { echo "the panel config $CONFIG is missing (run from the harness's checkout)" >&2; return 1; }
  if grep -Eq '^[[:space:]]*\[server\]' "$CONFIG"; then
    echo "$CONFIG has a [server] table: round $ROUND's server is this checkout's own code, in process" >&2
    return 1
  fi
}

if [ "$DRY" = 1 ]; then
  echo "# phase $PHASE, round $ROUND: the improved server is this checkout's own onedata_mcp/, in process (no server checkout)"
  echo "# PHASEB_COMMIT=${PHASEB_COMMIT:-<unset: a real run refuses>}${PHASEB_SKIP:+  PHASEB_SKIP=$PHASEB_SKIP}"
  if [ -z "$SERVER_TREE" ]; then
    echo "# onedata_mcp/ tree: <unset: the plan names none yet; a real run refuses until server_tree or PHASEB_SERVER_TREE does>"
  fi
  case $LANE in
    "")
      for l in "${LANE_LIST[@]}"; do show_lane "$l"; done
      by_hand=()
      for l in "${LANE_LIST[@]}"; do
        case " $TOGETHER " in *" $l "*) ;; *) by_hand+=("lane $l") ;; esac
      done
      note="with no --lane a real start runs lane"
      [ ${#TOGETHER_LIST[@]} -gt 1 ] && note="${note}s"
      note="$note $(join_with and "${TOGETHER_LIST[@]}") together"
      if [ ${#by_hand[@]} -gt 1 ]; then
        note="$note; $(join_with and "${by_hand[@]}") are started by hand"
      elif [ ${#by_hand[@]} -eq 1 ]; then
        note="$note; ${by_hand[0]} is started by hand"
      fi
      echo "# $note" ;;
    *) show_lane "$LANE" ;;
  esac
  exit 0
fi

preflight || exit 2
case $LANE in
  "")
    for l in "${TOGETHER_LIST[@]}"; do
      lane "$l" | sed -u "s/^/[lane $l] /" &
    done
    wait ;;
  *) lane "$LANE" ;;
esac
