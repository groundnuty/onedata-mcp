#!/usr/bin/env bash
# program-jail.sh: run ONE Python program that a model wrote, where it can see and reach nothing.
#
#   program-jail.sh <program.py> <in dir> <out dir> <result.tar>     (all four absolute paths)
#
# The program runs as `python3 /work/program.py /work/in /work/out`. It sees:
#   - /work/program.py and /work/in, read-only: copies that the harness has made;
#   - /work/out, which it may write: a tmpfs of OUT_MB, filled with what <out dir> holds;
#   - a read-only /usr without /usr/local, an empty /tmp of 16 MB, /proc of its own namespaces.
# Everything but /work/out and /tmp is read-only: a program that writes beside its output directory
# is told so. It used to write into the jail's own root, and the files were gone without a word.
# There is no network (its own, empty namespace), no /etc, no home, no variable of the caller, no
# other process, and no host path. When it ends, /work/out is packed into <result.tar>: the caller
# unpacks it as untrusted data.
#
# Limits: RUN_S seconds, MEM_MB of memory for each process, OUT_MB written (and as much printed), 64
# files open.
# It is made of cli-jail.sh's tools (bubblewrap); that one is for the agent CLIs, which need a network
# and their logins. This one gives neither.
#
# Exit: the program's status; 124 when the time was over; 2 for a usage or staging error.
set -u -o pipefail
RUN_S=${RUN_S:-600} MEM_MB=${MEM_MB:-2048} OUT_MB=${OUT_MB:-100}
die() { echo "program-jail: $*" >&2; exit 2; }
[ $# -eq 4 ] || die "usage: program-jail.sh <program.py> <in dir> <out dir> <result.tar>"
for p in "$@"; do case $p in /*) ;; *) die "not an absolute path: $p" ;; esac; done
[ -f "$1" ] && [ ! -L "$1" ] || die "no program"
[ -d "$2" ] && [ -d "$3" ] || die "no such directory"
for n in "$RUN_S" "$MEM_MB" "$OUT_MB"; do
  [[ $n =~ ^[1-9][0-9]{0,5}$ ]] || die "a limit that is no number"
done

LIBS=()
for l in /lib /lib64 /bin; do
  if [ -L "$l" ]; then LIBS+=(--symlink "$(readlink "$l")" "$l")
  elif [ -d "$l" ]; then LIBS+=(--ro-bind "$l" "$l"); fi
done

# fd 8: the packed output. The program itself gets no descriptor but 0, 1 and 2.
INNER='
  cp -r /work/before/. /work/out/ || exit 2
  ( ulimit -v $(('"$MEM_MB"' * 1024)); ulimit -f $(('"$OUT_MB"' * 1024)); ulimit -n 64; ulimit -c 0
    exec 8>&-; exec timeout -k 5 '"$RUN_S"' python3 -I /work/program.py /work/in /work/out </dev/null )
  code=$?
  cd /work/out && find . -mindepth 1 \( -type f -o -type d \) -print0 |
    tar --null --no-recursion --files-from=- -cf - >&8 || exit 2
  exit $code'
exec 8>"$4" || die "cannot write the result"
exec timeout -k 10 $((RUN_S + 60)) bwrap \
  --unshare-all --die-with-parent --new-session --clearenv \
  --setenv PATH /usr/bin --setenv LANG C.UTF-8 --setenv HOME /work \
  --setenv PYTHONDONTWRITEBYTECODE 1 \
  --ro-bind /usr /usr --tmpfs /usr/local "${LIBS[@]}" \
  --proc /proc --dev /dev --size $((16 * 1048576)) --tmpfs /tmp \
  --dir /work --ro-bind "$1" /work/program.py --ro-bind "$2" /work/in --ro-bind "$3" /work/before \
  --size $((OUT_MB * 1048576)) --tmpfs /work/out \
  --remount-ro / --hostname job --chdir /work /usr/bin/bash -c "$INNER"
