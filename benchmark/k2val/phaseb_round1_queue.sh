#!/usr/bin/env bash
# Phase B, round 1's run queue (design/23, "Phase B, round 1"; design/22, "Validation plan").
#
# Round 1 measures the configs of phase A on the IMPROVED server: this checkout's own
# onedata_mcp/ (master at f4d6b58: accommodation batches 2 and 3, #82), run in process, with no
# server checkout. Two kinds of run:
#
#   stage 1  PPAM's 18 scenarios at K=8, one run per config, run id ppam-b1-<config>.
#            lane 1  LLM Lab: qwen36 first (LLM Lab retires it on 2026-12-21), gemma, glm,
#                    deepseek, deepseek41, bielik
#            lane 2  the subscription (haiku-low, sonnet-low, sonnet-default), then agy-gemini-low
#            lane 3  the HPC models (qwen4, nanbeige, inkling): their own command, started when
#                    the framework serves them
#   stage 2  lane val: design/22's three validation runs, rd4-k8, transfers-k8 and smoke-batch2-1,
#            one after the other, the HPC batch and the smoke run last
#
#   benchmark/k2val/phaseb_round1_queue.sh [--lane 1|2|3|val] [--dry-run]
#   (or `make k2val-phaseb-queue [K2VAL_QUEUE_LANE=1|2|3|val] [K2VAL_QUEUE_DRY_RUN=1]`)
#
# With no --lane, lanes 1 and 2 run at once (their config sets are disjoint). Lane 3 and lane val
# are started by hand, when their models are served: lane 3 needs the HPC models, lane val is the
# validation plan's, planned for when phase A is complete and those models are back.
#
# WHY NO TWO RUNS OF ONE CONFIG OVERLAP (a config's space is shared by all its runs):
#   1. a lane runs one run at a time;
#   2. each config is in exactly one of lanes 1, 2 and 3, once, so stage 1's lanes can run side by
#      side;
#   3. every run holds a flock on each of its configs (and on its run id) for its whole length,
#      taken in sorted order, so two runs that share a config or a run id (the PPAM and the
#      validation runs, a lane started twice, lane val started early) take turns whatever order
#      the lanes were started in. A run that has to wait says so.
#   The dry-run lists the lanes in the order stage 1, then stage 2; lane val after lanes 1 to 3 is
#   the order that never waits.
#
# Run it from the harness's checkout (the one whose panel config holds the configs), in a session
# that outlives the terminal (tmux). It starts nothing else and stops nothing.
#
# Environment:
#   PHASEB_COMMIT     required for a real run: the harness commit this round runs at. HEAD must
#                     be it, the tracked files unchanged, no untracked file under onedata_mcp/,
#                     and onedata_mcp/ the tree the round is defined on (SERVER_TREE below).
#                     The first run writes it to $K2VAL_ROOT/ppam-queue/phaseb-round-1.commit:
#                     every later run, lane and start must be at it too, or at a harness-only
#                     change from it: a commit that descends from it with onedata_mcp/ and the
#                     dependencies (pyproject.toml, uv.lock, .python-version) unchanged, such as a
#                     harness fix the round's runs resume from (one server per round; delete the
#                     file to start the round again at another). The file is never rewritten:
#                     each run is given the pinned commit (`run --harness-base`), checks that its
#                     harness is that commit or such a change, and records which in run.json
#                     (each pass's `harness_change`); `make k2val-phaseb-check` checks it again.
#   PHASEB_SERVER_TREE  the tree object of onedata_mcp/ the round is defined on (default: the
#                     tree at f4d6b58, SERVER_TREE below). Set it only to run the round on another
#                     server on purpose (after a later change to onedata_mcp/, e.g. batch 4): the
#                     round then measures that server, and its report must say so.
#   VALFED_HOME       required: the validation federation's home (HOLD, tls/, evidence/)
#   PHASEB_SKIP       configs not served when the queue runs (comma-separated): left out of every
#                     lane and batch; a batch left with no config is dropped. A later start with
#                     them served resumes each run (it takes the trials not yet recorded).
#   PHASEB_TRANSFERS_BIELIK  1 (default): transfers-k8 also on bielik, a panel config since #76
#                     (design/22: "bielik too if it is a panel config by then"); 0: the eight
#   K2VAL_CONFIG      the panel config (default benchmark/k2val/k2val.valfed.toml)
#   K2VAL_ROOT        the artefact root (default $VALFED_HOME/evidence/k2val)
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
# line per run on stdout.
set -u -o pipefail

# onedata_mcp/'s tree object at f4d6b58 (`git rev-parse f4d6b58:onedata_mcp`): the server round 1
# is defined on. A commit the script itself is in cannot name itself, so the server is pinned by
# its tree, and the operator names the commit (PHASEB_COMMIT).
SERVER_TREE=${PHASEB_SERVER_TREE:-8406bc3cad5b603385c8e4a0af356bbb051d3bf7}

# LLM Lab. qwen36 goes first: its model listing gives it a shutdown_date of 2026-12-21.
LANE1=(qwen36 gemma glm deepseek deepseek41 bielik)
LANE2=(haiku-low sonnet-low sonnet-default agy-gemini-low)
LANE3=(qwen4 nanbeige inkling)
CLI_CONFIGS=" agy-gemini-low "

# Rough seconds for one PPAM run (144 trials), phase A's: the logs of the ppam-master-<config> and
# ppam-snapshot-<config> runs (their "DONE in" lines, three lanes at a time); for the HPC models,
# which phase A ran together in one run, 144 times each one's mean trial time (ended_at - started_at)
# over its valid records in ppam-{master,snapshot}-newmodels (the retried RESET_FAIL ones are left
# out), plus the 7 % a run adds to its trials.
ppam_est() {
  case $1 in
    qwen36) echo 5400 ;;
    gemma) echo 5100 ;;
    glm) echo 5600 ;;
    deepseek) echo 5600 ;;
    deepseek41) echo 5600 ;;
    bielik) echo 10500 ;;
    haiku-low) echo 5500 ;;
    sonnet-low) echo 5400 ;;
    sonnet-default) echo 5500 ;;
    agy-gemini-low) echo 6150 ;;
    qwen4) echo 5200 ;;
    nanbeige) echo 10500 ;;
    inkling) echo 6200 ;;
    *) echo 5500 ;;
  esac
}

# design/22, "Validation plan": the scenarios and K of each run, in the batches it gives. The
# configs of one run go in parallel, a trial at a time each, so a run takes about as long as its
# slowest config: the estimates are, per config, the sum over the scenarios of K times the mean
# trial time (ended_at - started_at) in earlier stored runs (rd-k8 to rd3-k8, the backfills,
# smoke-*: the same config, else the scenario's mean over the configs times the config's speed
# against the others in phase A), the slowest of the run's configs.
RD4=RE,REn,REo,REp,V6,V7
TRANSFERS=ST4,ST4i,ST7
SMOKE=FA,FAi,LC,LCi,LCp,LCo,SR1i,SR1n,RC,RCi,RCp,ST4,ST4i,V4,V5
# "<run id>|<configs>|<scenarios>|<K>|<rough seconds>". After 21 December qwen36 and qwencoder are
# gone, so design/22's fifth batch (rd4-k8-qwencoder-qwen36) does not exist.
VAL=(
  "rd4-k8-sonnet-medium-glm|sonnet-medium,glm|$RD4|8|8800"
  "transfers-k8-sonnet-medium-glm|sonnet-medium,glm|$TRANSFERS|8|1800"
  "rd4-k8-haiku-low-deepseek|haiku-low,deepseek|$RD4|8|8800"
  "transfers-k8-haiku-low-deepseek|haiku-low,deepseek|$TRANSFERS|8|1800"
  "rd4-k8-gemma|gemma|$RD4|8|9800"
  "transfers-k8-gemma|gemma|$TRANSFERS|8|1600"
)
if [ "${PHASEB_TRANSFERS_BIELIK:-1}" = 1 ]; then
  VAL+=("transfers-k8-bielik|bielik|$TRANSFERS|8|3100")
fi
VAL+=(
  "rd4-k8-qwen4-nanbeige-inkling|qwen4,nanbeige,inkling|$RD4|8|10500"
  "transfers-k8-qwen4-nanbeige-inkling|qwen4,nanbeige,inkling|$TRANSFERS|8|2600"
  "smoke-batch2-1|haiku-low,gemma,nanbeige,inkling,bielik|$SMOKE|3|6000"
)

LANE="" DRY=0
while [ $# -gt 0 ]; do
  case $1 in
    --lane) [ $# -ge 2 ] || { echo "--lane needs 1, 2, 3 or val" >&2; exit 2; }; LANE=$2; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
case $LANE in ""|1|2|3|val) ;; *) echo "--lane must be 1, 2, 3 or val" >&2; exit 2 ;; esac
: "${VALFED_HOME:?set VALFED_HOME}"
# The improved server is no server checkout. The Makefile reads these two from the environment
# (`?=`), so a value left over from phase A would turn a round-1 run into a baseline run.
if [ -n "${K2VAL_SERVER_CHECKOUT:-}" ] || [ -n "${K2VAL_SERVER_PYTHON:-}" ]; then
  echo "K2VAL_SERVER_CHECKOUT / K2VAL_SERVER_PYTHON are set: round 1's server is this checkout's own" >&2
  echo "code, in process. Unset them." >&2
  exit 2
fi
CONFIG=${K2VAL_CONFIG:-benchmark/k2val/k2val.valfed.toml}
ROOT=${K2VAL_ROOT:-$VALFED_HOME/evidence/k2val}
LOGS=$ROOT/ppam-queue
LOCKS=$LOGS/locks
PIN=$LOGS/phaseb-round-1.commit

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

skipped() { case ",${PHASEB_SKIP:-}," in *",$1,"*) return 0 ;; *) return 1 ;; esac; }

served() {  # <comma list>: the list without the configs in PHASEB_SKIP
  local out="" c
  local IFS=,
  for c in $1; do skipped "$c" || out=${out:+$out,}$c; done
  printf '%s' "$out"
}

count_items() { local IFS=,; set -- $1; echo $#; }

trials_of() {  # <configs> <scenarios> <k>: PPAM is the 18 scenarios
  local n_s
  if [ "$2" = PPAM ]; then n_s=18; else n_s=$(count_items "$2"); fi
  echo $(($(count_items "$1") * n_s * $3))
}

hours() {  # <seconds>: to a tenth of an hour
  local t=$(((${1} * 10 + 1800) / 3600))
  printf '%d.%d' $((t / 10)) $((t % 10))
}

lane_records() {  # <lane>: "<run id>|<configs>|<scenarios>|<K>|<rough seconds>", the unserved left out
  local c rec rid configs scen k est list
  case $1 in
    1|2|3)
      case $1 in 1) list=("${LANE1[@]}") ;; 2) list=("${LANE2[@]}") ;; 3) list=("${LANE3[@]}") ;; esac
      for c in "${list[@]}"; do
        skipped "$c" && continue
        printf 'ppam-b1-%s|%s|PPAM|8|%s\n' "$c" "$c" "$(ppam_est "$c")"
      done ;;
    val)
      for rec in "${VAL[@]}"; do
        IFS='|' read -r rid configs scen k est <<<"$rec"
        configs=$(served "$configs")
        [ -n "$configs" ] || continue
        printf '%s|%s|%s|%s|%s\n' "$rid" "$configs" "$scen" "$k" "$est"
      done ;;
  esac
}

load_lane() {  # <lane>: RECS = its records
  local line
  RECS=()
  while IFS= read -r line; do RECS+=("$line"); done < <(lane_records "$1")
}

lane_title() {
  case $1 in
    1) echo "LLM Lab, qwen36 first (LLM Lab retires it on 2026-12-21)" ;;
    2) echo "the subscription, then agy-gemini-low (scanned first)" ;;
    3) echo "the HPC models, started when the framework serves them" ;;
    val) echo "design/22's validation runs one after the other, the HPC batch and the smoke run last" ;;
  esac
}

build_args() {  # <run id> <configs> <scenarios> <k>: ARGS = the make k2val arguments
  ARGS=(K2VAL_CONFIG="$CONFIG" K2VAL_MODELS="$2" K2VAL_SCENARIOS="$3" K2VAL_K="$4" K2VAL_RID="$1"
        K2VAL_ARTEFACT_ROOT="$ROOT" K2VAL_SERVER_CHECKOUT= K2VAL_SERVER_PYTHON=
        K2VAL_HARNESS_BASE="$(cat "$PIN" 2>/dev/null)")
  [ -f "$ROOT/$1/run.json" ] && ARGS+=(K2VAL_RESUME=1)
  return 0
}

cli_configs_of() {  # <configs>: the CLI configs among them
  local c out=""
  local IFS=,
  for c in $1; do case $CLI_CONFIGS in *" $c "*) out="$out $c" ;; esac; done
  printf '%s' "${out# }"
}

show_lane() {  # <lane>: the dry run
  local rec rid configs scen k est n secs=0 total=0 runs=0 locks cli stage
  load_lane "$1"
  for rec in ${RECS[@]+"${RECS[@]}"}; do
    IFS='|' read -r rid configs scen k est <<<"$rec"
    total=$((total + $(trials_of "$configs" "$scen" "$k"))) secs=$((secs + est)) runs=$((runs + 1))
  done
  stage=1; [ "$1" = val ] && stage=2
  echo "# lane $1 (stage $stage): $(lane_title "$1"): $runs runs, $total trials, about $(hours $secs) h"
  for rec in ${RECS[@]+"${RECS[@]}"}; do
    IFS='|' read -r rid configs scen k est <<<"$rec"
    n=$(trials_of "$configs" "$scen" "$k")
    locks=$(printf '%s\n' ${configs//,/ } "run-$rid" | LC_ALL=C sort | tr '\n' ' ')
    echo "# run $rid: $n trials, about $(hours "$est") h; locks: ${locks% }"
    build_args "$rid" "$configs" "$scen" "$k"
    for cli in $(cli_configs_of "$configs"); do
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
  tree=$(git rev-parse HEAD:onedata_mcp 2>/dev/null)
  [ "$tree" = "$SERVER_TREE" ] ||
    { refuse "$1" "onedata_mcp/ is tree ${tree:0:12}, not the round's ${SERVER_TREE:0:12}"; return 1; }
  mkdir -p "$LOGS"
  tmp=$(mktemp "$LOGS/.pin.XXXXXX") || return 1
  printf '%s\n' "$head" >"$tmp"
  if ln "$tmp" "$PIN" 2>/dev/null; then
    say "round 1 is pinned to ${head:0:12} ($PIN)"
  else
    pinned=$(cat "$PIN" 2>/dev/null)
    if [ "$pinned" != "$head" ]; then
      why=$(harness_change_problem "$pinned" "$head")
      if [ -n "$why" ]; then
        rm -f "$tmp"
        refuse "$1" "round 1 was started at ${pinned:0:12}, and HEAD ${head:0:12} is no harness-only change from it: $why"
        return 1
      fi
      say "$1: round 1 is pinned to ${pinned:0:12}; HEAD ${head:0:12} is a harness-only change from it (the same onedata_mcp/ tree and dependencies)"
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
  wait_hold
  check_round "$rid" || return 1
  if [ -f "$ROOT/$rid/run.json" ] && ! check_record "$rid"; then
    refuse "$rid" "an earlier pass of this run is not in process on the round's server"
    return 1
  fi
  mkdir -p "$LOGS"
  for cli in $(cli_configs_of "$configs"); do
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
    say "$rid: RECORD MISMATCH: the run is not a round-1 run; do not use it"
  return 0
}

run_one() {  # <run id> <configs> <scenarios> <k>: do_run, holding a flock per config and per run id
  local rid=$1 configs=$2 names n fd
  mkdir -p "$LOCKS"
  names=$(printf '%s\n' ${configs//,/ } "run-$rid" | LC_ALL=C sort)
  (
    for n in $names; do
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
  local rec rid configs scen k est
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
    echo "$CONFIG has a [server] table: round 1's server is this checkout's own code, in process" >&2
    return 1
  fi
}

if [ "$DRY" = 1 ]; then
  echo "# phase B, round 1: the improved server is this checkout's own onedata_mcp/, in process (no server checkout)"
  echo "# PHASEB_COMMIT=${PHASEB_COMMIT:-<unset: a real run refuses>}${PHASEB_SKIP:+  PHASEB_SKIP=$PHASEB_SKIP}"
  case $LANE in
    "") for l in 1 2 3 val; do show_lane "$l"; done
        echo "# with no --lane a real start runs lanes 1 and 2 together; lane 3 and lane val are started by hand" ;;
    *) show_lane "$LANE" ;;
  esac
  exit 0
fi

preflight || exit 2
case $LANE in
  1|2|3|val) lane "$LANE" ;;
  "")
    lane 1 | sed -u 's/^/[lane 1] /' &
    lane 2 | sed -u 's/^/[lane 2] /' &
    wait ;;
esac
