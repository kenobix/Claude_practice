#!/usr/bin/env bash
set -euo pipefail

: "${JAVA_BIN:?Set JAVA_BIN to the existing JDK 21 java binary}"
: "${TLC_JAR:?Set TLC_JAR to the existing tla2tools jar}"
model_dir=$(cd -- "$(dirname -- "$0")" && pwd)
available=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
(( available >= 3 * 1024 * 1024 )) || { echo 'TLC requires 3 GiB available' >&2; exit 1; }
scratch=$(mktemp -d)
cp -- "$model_dir"/{DurableVote.tla,Normal.cfg,ForgetVote.cfg} "$scratch"
cd -- "$scratch"
cpu=$(taskset -pc $$ | awk '{print $NF}' | cut -d, -f1 | cut -d- -f1)

run() {
    timeout --kill-after=5s 115s /usr/bin/time -o "$1.rss" -f '%M' \
        taskset -c "$cpu" "$JAVA_BIN" -Xms32m -Xmx384m -XX:ActiveProcessorCount=1 \
        -Djava.io.tmpdir="$scratch" -cp "$TLC_JAR" tlc2.TLC \
        -workers 1 -fp 0 -seed 391206 -noGenerateSpecTE -config "$1.cfg" DurableVote.tla
}

echo "Raw TLC evidence: $scratch"
run Normal > Normal.log 2>&1
grep -F 'No error has been found.' Normal.log
mutant_rc=0
run ForgetVote > ForgetVote.log 2>&1 || mutant_rc=$?
[[ "$mutant_rc" == 12 ]]
grep -F 'Invariant ElectionSafety is violated.' ForgetVote.log
grep -E 'states generated|depth of the complete' Normal.log
for model in Normal ForgetVote; do
    rss=$(tail -1 "$model.rss")
    (( rss <= 2 * 1024 * 1024 ))
    printf '%s peak RSS %s KiB\n' "$model" "$rss"
done
