# G3 GPU予備実験の再現手順

基準mainは `a24a30c2dde0bf9810fe24acf7d255d00873d156`。Python 3.12.3 とG1の固定venvを使う。入力はseed `261203` から作る合成IDのみ。GPUドライバ、venv、Git参照、既存worktreeには手を加えない。GPUジョブの上限は同時1件とし、開始前に他の計算ジョブを確認する。全GPU試験は再実行込みで60分以内に収める。

## 試験構成と適用範囲

- 数値照合は共通のパラメータ、入力ID、教師、mask、SGD初期状態から得たCPU FP32とGPU FP32を比較し、GPU FP32をGPU BF16の参照に使う。TF32、dropout、BF16縮約精度の低下を使わない。BF16でも損失集計、パラメータ、optimizerの状態はFP32。FP32は `atol=1e-5, rtol=1e-4`、BF16は `atol=1e-5, rtol=1.6e-2` を全比較対象に固定する。固定fixtureの重みと教師に二進分数を使い、縮約を小規模に抑えてCPU FP32と比較する。BF16は線形演算での丸めを見込み、損失に0.01を足した負例を両方の許容差で検出する。更新差分は重みとは別に比較する。
- 計測は合成next-token、語彙128、幅64、系列128、batch 16、勾配蓄積なし。埋込みと射影の小構成で、実モデルのattention・長い系列・データ前処理の性能は計測対象外。更新ごとに非有限損失・勾配を確認し、初期20更新をウォームアップとする。GPUを同期し、5分の全区間と15秒間隔のサンプルを記録する。GPU全体のVRAM使用率85%以上、GPU温度80℃以上、表示電力が表示上限超え、WSL availableが3 GiB未満、Swap使用量変化を認めたら中断する。長時間の安全性をこの計測から外挿しない。
- 再開試験は短い期限を2回目の更新境界で確認して保存する。3回目を試みる別プロセスを候補保存後・公開直前にSIGKILLし、正常な2 step版の保全を確認する。再開後と連続6 stepのサンプル順、モデル、optimizer、scheduler、sampler、CPU・CUDA乱数を比較する。試験専用に自作したcheckpointだけを `weights_only=True` でロードする。ファイルの保存と前版保持は標準サンドボックスで起動した保存担当が行う。明示的な固定入力、短い試験、前版保全が対象で、停電や本学習用のデータ・語彙・モデルには適用しない。

## 実行

標準サンドボックスのシェルで保存担当を起動したままにする。以下は新規の私有ディレクトリを作成し、そのパスを表示する。

```bash
cd /home/kenshin/projects/Claude_practice/261130/g3_fixture
umask 077
out=$(mktemp -d /tmp/claude-practice-g3-gpu-XXXXXX)
touch "$out/worker.lock"
mkdir "$out/bench"
sha256sum checkpoint_store.py gpu_smoke.py tests/test_gpu_smoke.py > "$out/FIXTURE-SHA256SUMS"
python3 -B checkpoint_store.py "$out" > "$out/checkpoint-store.log" 2>&1 &
resume_pid=$!
python3 -B checkpoint_store.py "$out/bench" > "$out/bench/checkpoint-store.log" 2>&1 &
bench_pid=$!
trap 'kill "$resume_pid" "$bench_pid" 2>/dev/null || true' EXIT
printf '%s\n' "$out"
wait
```

GPUを利用できる実行経路で、表示されたパスを最終引数に指定する。標準サンドボックスでGPUにアクセスできない場合は、GPU実行だけの単発承認を得る。GPU側はプロジェクトやcheckpointへ直接書き込まず、保存担当と模擬データを名前付きパイプで受け渡す。インターネット経由の取得や送信は行わない。

```bash
env PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 \
  CUBLAS_WORKSPACE_CONFIG=:4096:8 CUDA_CACHE_DISABLE=1 \
  /home/kenshin/.local/share/claude-practice/g1/261202/venv/bin/python \
  /home/kenshin/projects/Claude_practice/261130/g3_fixture/gpu_smoke.py \
  suite /tmp/表示された試験ディレクトリ名
```

数値照合の単独試験は固定venvで `python -m pytest -p no:cacheprovider -q tests/test_gpu_smoke.py`。GPU経路を個別実行する場合のみ `G3_RUN_CUDA=1` と上記CUDA設定を指定し、別のGPU試験が終わったことと残り時間枠を確認する。主試験の `suite` はGPU数値比較を必ず行う。合否判定時は `events.jsonl` と `bench/events.jsonl` を照合する。試験終了後は保存担当を停止し、checkpointのバイナリはGitに含めない。

## 既存の証跡を照合する

G3は合成fixtureと固定環境で必須5項目に合格し、利用者が独立最終レビューの残存Low 1件を含めて正式受入を承認した。 [承認記録](../work_log.md#g3の正式受入2026-12-03)

このディレクトリで以下を実行すると、GPUを起動せずに固定fixtureと保存したログ・集計を照合できる。

```bash
sha256sum -c evidence/FIXTURE-SHA256SUMS
(cd evidence && sha256sum -c SHA256SUMS)
```

checkpointのバイナリはGit管理外の当時の私有一時領域 `/tmp/claude-practice-g3-gpu-wCxBGH` に保管した。下表は同ディレクトリからの相対パス。Gitには[集計とハッシュ](evidence/reconciled.json)・[原ログのマニフェスト](evidence/SHA256SUMS)・[照合スクリプト](evidence/reconcile.py)を残す。一時領域が失われた場合はバイナリ自体の照合はできない。

| バイナリ | SHA-256 |
|---|---|
| `last.pt` | `fc7db1902b966bd8e002c9c4e735f624d61627c0440115a2c7e1bdecd0c73bbf` |
| `reference.pt` | `fc7db1902b966bd8e002c9c4e735f624d61627c0440115a2c7e1bdecd0c73bbf` |
| `previous.pt` | `5c13885ecea0abf50befc3e9b7731d1882722014ad0ca43de2d220d6002d13dd` |
| `bench/last.pt` | `66a109d3ae2dbd105d2248ec30dc6ceb87a4ff777878309b7fc975bd015a1bda` |

CPU予備試験の対照バイナリもGit管理外の私有一時領域に保管した。ログは同じマニフェストで照合する。

| バイナリ | SHA-256 |
|---|---|
| `/tmp/claude-practice-g3-cpu-qID2R5/last.pt` | `72b4f1bc2f8cfaf9b5e1d82f450e6770528b3abaf96f1657f03a31e2517dcb86` |
| `/tmp/claude-practice-g3-cpu-qID2R5/reference.pt` | `72b4f1bc2f8cfaf9b5e1d82f450e6770528b3abaf96f1657f03a31e2517dcb86` |
| `/tmp/claude-practice-g3-cpu-qID2R5/previous.pt` | `ede06f10d5116e8cd651090e8bb1e41f71e856677f91f5bf39394eeca92a5cde` |
