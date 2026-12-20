#!/usr/bin/env bash
# Round 1's queue (design/23): phaseb_queue.sh at round 1, whatever PHASEB_ROUND says. Kept so the
# commands round 1 was started with, and the notes that give them, still work unchanged.
#   benchmark/k2val/phaseb_round1_queue.sh [--lane 1|2|3|val] [--dry-run]
PHASEB_ROUND=1 exec "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/phaseb_queue.sh" "$@"
