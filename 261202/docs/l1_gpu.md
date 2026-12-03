# L1のGPU照合

`configs/l1.json` のモデルを使い、CPUとRTX 5070 TiでFP32のlogits、平均損失、全パラメータの勾配を照合します。同じ初期重みと固定の合成ID 3系列を使い、有効な予測位置は80個です。比較は `atol=1e-5, rtol=1e-4`、TF32無効。損失に0.01を加えた負例が許容差から外れることも確認します。

## 実行条件

GPUジョブは同時1件までです。照合スクリプトは開始前にほかのGPU計算プロセスを調べます。開始・終了時に機器全体のVRAM使用量、GPU温度、WSL availableメモリ、Swap使用量を採取します。ほかのGPU計算プロセスを検出した場合、VRAM使用量85%以上、GPU温度80℃以上、WSL availableメモリ3 GiB未満、またはSwap使用量の変化を観測した場合は停止します。標準サンドボックスでGPUアクセスが拒否されたときは、以下の照合コマンドに限って単発承認を取得します。上限は終了猶予を含めて90秒です。

```bash
cd 261202
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
minilm_tmp=$(mktemp -d /tmp/claude-practice-261202-l1-gpu-XXXXXXXX)

env PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src" \
  TMPDIR="$minilm_tmp" XDG_CACHE_HOME="$minilm_tmp/cache" \
  OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 CUBLAS_WORKSPACE_CONFIG=:4096:8 CUDA_CACHE_DISABLE=1 \
  timeout --kill-after=5s 85s "$minilm_python" -B "$PWD/tools/l1_gpu_check.py"
```

一時領域の作成とログ保存は標準サンドボックスのシェルで行います。GPU実行部分は、合成入力でforwardとbackwardを各1回行い、結果を標準出力へ書き出します。固定の合成IDだけを使い、optimizer更新と学習データの読込みはありません。出力の `L1-GPU-FP32`、終了コード、最大誤差、資源の観測値を受入記録に反映します。末尾に `--cpu-smoke` を付けると、GPUにアクセスせずに比較処理と負例検出を確認できます。

L1のGPU照合を終えたら、固定SHAと原ログを独立確認に回します。G3.2〜G3.4の採用構成での再確認とL2の個別学習枠の承認は、L2開始前の別工程です。
