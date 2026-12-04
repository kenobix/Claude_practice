#!/usr/bin/bash
set -euo pipefail
umask 077
if [[ "$(/usr/bin/id -u)" = 0 ]]; then
    echo 'P0 requires the approved non-root WSL user' >&2
    exit 2
fi

if [[ $# != 4 ]]; then
    echo 'usage: p0_run.sh <fixed SHA> <fixed venv Python> <final review archive> <new /tmp output>' >&2
    exit 2
fi

expected_sha=$1
python=$2
archive=$3
output=$4
tools_dir=$(cd -- "$(dirname -- "$0")" && pwd -P)
root=$(cd -- "$tools_dir/../.." && pwd -P)
git_read=(/usr/bin/env -i PATH=/usr/bin:/bin GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null
          /usr/bin/git --no-optional-locks -c core.fsmonitor=false -C "$root")
test "$("${git_read[@]}" rev-parse HEAD)" = "$expected_sha"
changed=$("${git_read[@]}" status --porcelain=v1 --untracked-files=all -- 261202 261204-phase3)
ignored=$("${git_read[@]}" ls-files --others --ignored --exclude-standard -- 261202/src 261204-phase3/tools)
if [[ -n "$changed" || -n "$ignored" ]]; then
    echo 'P0 requires the reviewed checkout without local code or source cache changes' >&2
    exit 2
fi
test -x "$python"
exec /usr/bin/env -i PATH=/usr/bin:/bin LC_ALL=C CUDA_VISIBLE_DEVICES=0 \
    LD_LIBRARY_PATH=/usr/lib/wsl/lib OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 \
    OPENBLAS_NUM_THREADS=2 CUDA_CACHE_DISABLE=1 \
    "$python" -s -B "$tools_dir/p0_run.py" "$expected_sha" "$archive" "$output"
