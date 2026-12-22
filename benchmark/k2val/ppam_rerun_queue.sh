#!/usr/bin/env bash
# The PPAM re-run's queue for the non-lease legs (design/21, "The queue for the non-lease legs"):
# three lanes side by side, each running its configs in turn, each config's (a) run and then its
# (b) run, so a config's two runs never overlap (they share its space). Lane 3 holds the three
# configs added on 2026-12-17 (bielik, llama33, deepseek41; design/10, "The LLM Lab trio").
#
#   benchmark/k2val/ppam_rerun_queue.sh [--lane 1|2|3] [--dry-run]
#   (or `make k2val-ppam-queue [K2VAL_QUEUE_LANE=1|2|3] [K2VAL_QUEUE_DRY_RUN=1]`)
#
# With no --lane the three lanes run at once. The earlier batches of runs went two at a time (the
# host's load limit), and lanes 1 and 3 share LLM Lab's one key: if that limit still holds, start
# lane 3 on its own, once lane 1 or lane 2 has ended (--lane 3).
#
# Run it from the harness's checkout (the one whose panel config holds the configs), in a
# session that outlives the terminal (tmux). It starts nothing else and stops nothing.
#
# Environment:
#   VALFED_HOME       required: the validation federation's home (HOLD, tls/, evidence/)
#   PPAM_SERVER_A     required: the (a) server's checkout, master at #72 (PINNED_A below), clean
#   PPAM_SERVER_B     required: the (b) server's checkout, PPAM's snapshot (PINNED_B), clean
#   K2VAL_CONFIG      the panel config (default benchmark/k2val/k2val.valfed.toml)
#   K2VAL_ROOT        the artefact root (default $VALFED_HOME/evidence/k2val)
#   K2VAL_FEDERATION_GATE, K2VAL_MAX_LOAD5  the gate's two options (design/10, "A degraded
#                     federation"), passed to every run; unset: off
#
# Before each run: waits while $VALFED_HOME/HOLD exists (polled every 60 s), and checks that each
# server checkout is still at its pinned commit with a clean tree. A run whose directory already
# holds a run.json is resumed (K2VAL_RESUME=1). A CLI config (agy-gemini-low) is scanned for the
# run's server first; the run itself skips it unless that scan is clean. A failed run is logged
# and the lane goes on. Logs: $K2VAL_ROOT/ppam-queue/<run id>.log, and one line per run on stdout.
set -u -o pipefail

PINNED_A=c5a47c489744da53e4f9bb3c9e3634c12d8bb10f  # master at #72 (design/21)
PINNED_B=08e201b391560efec5062a612b7a7a4deabba4d6  # PPAM's snapshot, ppam2026/14-tools
# LLM Lab. qwen36 goes first: LLM Lab's model listing gives it a shutdown_date of 2026-12-21
# (checked 2026-12-17). qwencoder is not re-run: it was not in PPAM (operator, 2026-12-17).
LANE1=(qwen36 gemma glm deepseek)                            # LLM Lab
LANE2=(haiku-low sonnet-low sonnet-default agy-gemini-low)   # the subscription, then agy
# LLM Lab, added 2026-12-17. llama33 is not re-run: an older model that was not in PPAM, and
# LLM Lab retires it on 2026-12-21 (operator, 2026-12-17).
LANE3=(bielik deepseek41)
CLI_CONFIGS=" agy-gemini-low "

LANE="" DRY=0
while [ $# -gt 0 ]; do
  case $1 in
    --lane) [ $# -ge 2 ] || { echo "--lane needs 1, 2 or 3" >&2; exit 2; }; LANE=$2; shift 2 ;;
    --dry-run) DRY=1; shift ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
case $LANE in ""|1|2|3) ;; *) echo "--lane must be 1, 2 or 3" >&2; exit 2 ;; esac
: "${VALFED_HOME:?set VALFED_HOME}" "${PPAM_SERVER_A:?set PPAM_SERVER_A}" "${PPAM_SERVER_B:?set PPAM_SERVER_B}"
CONFIG=${K2VAL_CONFIG:-benchmark/k2val/k2val.valfed.toml}
ROOT=${K2VAL_ROOT:-$VALFED_HOME/evidence/k2val}
LOGS=$ROOT/ppam-queue

say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }

pinned() {  # <checkout> <commit>: at that commit, tracked files unchanged
  local head
  head=$(git -C "$1" rev-parse HEAD 2>/dev/null) || return 1
  [ "$head" = "$2" ] && [ -z "$(git -C "$1" status --porcelain --untracked-files=no)" ]
}

wait_hold() {
  while [ -e "$VALFED_HOME/HOLD" ]; do
    say "HOLD present: waiting"
    sleep 60
  done
}

run_one() {  # <config> <a|b>
  local config=$1 side=$2 server pin rid name
  if [ "$side" = a ]; then server=$PPAM_SERVER_A pin=$PINNED_A name=master
  else server=$PPAM_SERVER_B pin=$PINNED_B name=snapshot; fi
  rid=ppam-$name-$config
  local make_args=(K2VAL_CONFIG="$CONFIG" K2VAL_MODELS="$config" K2VAL_SCENARIOS=PPAM K2VAL_K=8
                   K2VAL_RID="$rid" K2VAL_SERVER_CHECKOUT="$server" K2VAL_ARTEFACT_ROOT="$ROOT")
  [ -f "$ROOT/$rid/run.json" ] && make_args+=(K2VAL_RESUME=1)
  [ -n "${K2VAL_FEDERATION_GATE:-}" ] && make_args+=(K2VAL_FEDERATION_GATE="$K2VAL_FEDERATION_GATE")
  [ -n "${K2VAL_MAX_LOAD5:-}" ] && make_args+=(K2VAL_MAX_LOAD5="$K2VAL_MAX_LOAD5")
  if [ "$DRY" = 1 ]; then
    case $CLI_CONFIGS in *" $config "*)
      echo "make k2val-scan K2VAL_CONFIG=$CONFIG K2VAL_MODELS=$config K2VAL_ARTEFACT_ROOT=$ROOT K2VAL_SERVER_CHECKOUT=$server" ;;
    esac
    echo "make k2val ${make_args[*]}"
    return 0
  fi
  wait_hold
  if ! pinned "$server" "$pin"; then
    say "$rid: REFUSED, $server is not at ${pin:0:12} with a clean tree"
    return 1
  fi
  mkdir -p "$LOGS"
  local rc
  case $CLI_CONFIGS in *" $config "*)
    SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" make k2val-scan K2VAL_CONFIG="$CONFIG" \
      K2VAL_MODELS="$config" K2VAL_ARTEFACT_ROOT="$ROOT" K2VAL_SERVER_CHECKOUT="$server" \
      >>"$LOGS/$rid.log" 2>&1
    say "$rid: scan exit $? (the run skips $config unless it is clean)" ;;
  esac
  say "$rid: start"
  SSL_CERT_FILE="$VALFED_HOME/tls/ca-bundle.pem" make k2val "${make_args[@]}" >>"$LOGS/$rid.log" 2>&1
  rc=$?
  say "$rid: end, exit $rc"
  return 0
}

lane() {
  local config
  for config in "$@"; do
    run_one "$config" a
    run_one "$config" b
  done
}

case $LANE in
  1) lane "${LANE1[@]}" ;;
  2) lane "${LANE2[@]}" ;;
  3) lane "${LANE3[@]}" ;;
  "")
    if [ "$DRY" = 1 ]; then
      echo "# lane 1"; lane "${LANE1[@]}"; echo "# lane 2"; lane "${LANE2[@]}"
      echo "# lane 3"; lane "${LANE3[@]}"
    else
      lane "${LANE1[@]}" | sed -u 's/^/[lane 1] /' &
      lane "${LANE2[@]}" | sed -u 's/^/[lane 2] /' &
      lane "${LANE3[@]}" | sed -u 's/^/[lane 3] /' &
      wait
    fi ;;
esac
