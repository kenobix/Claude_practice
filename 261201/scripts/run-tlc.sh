#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
source "$script_dir/lab-env.sh"

if [[ $# != 2 || ! $1 =~ ^[A-Za-z][A-Za-z0-9_]*$ || ! $2 =~ ^[A-Za-z][A-Za-z0-9_]*$ ]]; then
    printf '%s\n' 'Usage: bash run-tlc.sh MODULE CONFIG_BASENAME' >&2
    exit 2
fi

module=$1
config=$2
spec_dir="$script_dir/../spec"
run_dir="$LAB_TMP/tlc-$config"
test -r "$spec_dir/$module.tla"
test -r "$spec_dir/$config.cfg"
mkdir -- "$run_dir"
cp -- "$spec_dir/"*.tla "$spec_dir/$config.cfg" "$run_dir/"
cd -- "$run_dir"
sha256sum -- *.tla "$config.cfg" > inputs.sha256
awk '/^MemAvailable:|^SwapFree:|^SwapTotal:/' /proc/meminfo > memory.before
if ! awk '$1 == "MemAvailable:" { ready = $2 >= 3 * 1024 * 1024 } END { exit !ready }' memory.before; then
    printf '%s\n' 'TLC requires at least 3 GiB MemAvailable under the operating plan.' >&2
    exit 75
fi

command=(timeout 10m java -Xmx4g -XX:-UsePerfData "-Djava.io.tmpdir=$TMPDIR"
    -cp "$TLA_JAR" tlc2.TLC -workers 2 -fp 0 -noGenerateSpecTE
    -metadir "$run_dir/states" -dumpTrace json trace.json -config "$config.cfg" "$module")
printf '%q ' "${command[@]}" > command.txt
printf '\n' >> command.txt
status=0
/usr/bin/time -f 'elapsed=%es peak_rss_kib=%M' -o time.txt "${command[@]}" > stdout.log 2> stderr.log || status=$?
printf '%s\n' "$status" > exit-code.txt
awk '/^MemAvailable:|^SwapFree:|^SwapTotal:/' /proc/meminfo > memory.after
cat stdout.log stderr.log
exit "$status"
