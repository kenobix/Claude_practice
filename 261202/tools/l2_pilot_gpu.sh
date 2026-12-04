#!/bin/bash
# Authorized GPU worker. The standard-sandbox collector owns the log file.
set -eu
endpoint="${1:?provide a private endpoint}"
printf 'MINILM_GPU_START '
date +%Y-%m-%dT%H:%M:%S.%N%:z
status=0
/usr/bin/time -f 'MINILM_GPU_TIME elapsed_seconds=%e user_seconds=%U system_seconds=%S max_rss_kib=%M status=%x' \
  /usr/bin/timeout --kill-after=10s 170s /bin/bash -c '
    set -eu
    project=/home/kenshin/projects/Claude_practice-261202/261202
    venv="$HOME/.local/share/claude-practice/g1/261202/venv"
    endpoint="$1"
    slot_start=$("$venv/bin/python" -I -S -B -c "import time; print(time.monotonic())")
    [[ "$endpoint" == /tmp/claude-practice-261202-l2-pilot-* && "${endpoint#/tmp/}" != */* ]]
    [[ -O "$endpoint" && ! -L "$endpoint" && "$(stat -c "%a" "$endpoint")" == 700 ]]
    [[ -p "$endpoint/run.fifo" && ! -L "$endpoint/run.fifo" ]]
    exec > "$endpoint/run.fifo" 2>&1

    cd "$project"
    sha256sum --strict --quiet -c configs/l2-launch.sha256
    sha256sum --strict --quiet -c configs/l2-active.sha256
    exec /usr/bin/env CUDA_VISIBLE_DEVICES=0 CUBLAS_WORKSPACE_CONFIG=:4096:8 CUDA_CACHE_DISABLE=1 \
      PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$project/src" \
      TMPDIR="$endpoint" XDG_CACHE_HOME="$endpoint/cache" TORCHINDUCTOR_CACHE_DIR="$endpoint/torchinductor" \
      OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 MINILM_SLOT_START="$slot_start" \
      "$venv/bin/python" -B -m minilm.pilot --gpu --config configs/pilot.json --endpoint "$endpoint"
  ' minilm-pilot "$endpoint" || status=$?
printf 'MINILM_GPU_END '
date +%Y-%m-%dT%H:%M:%S.%N%:z
printf 'MINILM_GPU_EXIT %s\n' "$status"
exit "$status"
