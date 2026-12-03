# L2開始前のG3.2〜G3.4再確認

L1で正式受入した5,167,872パラメータのDecoder-only Transformerを使用する。[L1設定](../configs/l1.json)・[pilot設定](../configs/pilot.json)・[受入記録](acceptance.md#l1の正式受入)

## 採用設定と予算

| 項目 | 固定条件 |
|---|---|
| 精度 | FP32。L1で照合済みの精度を採用し、同じ設定で数値・性能・再開を確認する。TF32無効。BF16照合とscalerは今回の構成では適用外 |
| バッチ | 1系列128位置（context上限256）、microbatch 4、勾配蓄積2、実効8系列。paddingを除いた予測対象数で損失と勾配を正規化する |
| Optimizerとscheduler | AdamW、初期学習率 `3e-4`、`eps=1e-6`、weight decay `0.01`。更新ごとにExponentialLRで学習率を `0.999` 倍する |
| データ | L0の固定train 1,958系列、1周182,002有効token。BOSを入力に使いEOSを予測対象に含める。長い文書の窓の端は1位置だけ共有し、文書間の予測対は作らない |
| データの再利用 | 100万token相当は約5.49周（5周と約0.49周）。最後は次の更新で上限を超える前に停止する。validationは247系列、22,924有効token |
| 評価と保存 | 本学習の設定はvalidationと保存を100更新ごとに実行し、開始時と正常な停止境界でも保存する。今回の再確認では定常区間の後にvalidationと保存を各1回計測する |
| 容量 | CPUで実測したcheckpointは約62.1 MB（約59.2 MiB）。1件80 MiBを上限とし、両試験の確定版と書込み中の候補を合わせて最大320 MiBを計画する。WSL・Windowsの空き50 GiBに書込み分を加えて確保する |
| L2本学習の停止 | 100万有効tokenまたは開始から2時間の早い方。更新境界で停止要求を確認する。非有限値、OOM、容量不足などの異常時は最後に確定したcheckpointを保持する |

本学習の時間は、予定有効token数を採用構成で実測した定常tokens/sで割り、評価・保存の実測時間に各予定回数を掛けた分と立上げ時間を加える。G3の旧合成fixtureの速度は見積もりに使わない。[採用構成の実測と見積もり](#修正版のgpu再確認と本学習の予算)

## 確認範囲

- **G3.2の損失演算確認**。前回停止した損失経路を、固定の合成IDとpadding付きFP32 logitsで先に実行する。`G3.2-loss-kernel` は `torch.use_deterministic_algorithms(True)` と `warn_only=False` を確認し、forward・backward、除外位置の勾配0、CPUとGPUの損失・logits勾配の一致を検査する。許容差は `atol=1e-5, rtol=1e-4`。合格後に採用モデルでG3.2へ進む。
- **G3.2**。固定の合成ID、初期重み、AdamW、schedulerを共有してCPU FP32とGPU FP32を比較する。対象はlogits、平均損失、勾配、1更新後の重みと更新差分。全対象に `atol=1e-5, rtol=1e-4` を事前固定し、不一致0件を合格とする。損失と共有埋込みの更新差分に0.01を足した負例を拒否し、共有埋込みの更新が0でないことも確認する。
- **G3.3**。採用データと設定で20更新のウォームアップ後、定常区間は5分に達した更新境界で終了する。GPUを同期し、有効予測token数を更新区間の秒数で割る。約15秒間隔でVRAM全体、温度・電力、WSL availableメモリ・Swapを記録する。PyTorchのpeak allocated/reservedを別記し、validationとcheckpoint保存を定常区間の後に計測する。保存の計測用checkpointはハッシュを確認して削除する。
- **G3.4**。連続4更新を対照とし、2更新で期限停止して保存し、残り2更新を再開する。サンプル順、step、累計token、重み、optimizer、scheduler、sampler、CPU/CUDA乱数の完全一致を求める。候補ファイルの半分を書いた保存子プロセスを強制終了し、直前版の保全を確認する。非有限勾配と容量不足を模擬注入し、停止理由と直前版の保全を確認する。train・Tokenizerの固定ハッシュを検証し、別の入力を指すcheckpointを拒否する。FIFOからの読取り時間と、復元処理開始からデバイス同期までの時間を別々に計測する。

## GPU再確認の単発承認

修正版には新しい単発承認が必要。承認対象はRTX 5070 Ti 1台での `tools/l2_recheck.py --gpu --endpoint <専用一時領域>` 1回。FP32のG3.2〜G3.4に限定し、GPU側の上限は終了猶予を含め **7分**。利用するのは固定venvと `261202/` のモデル・設定、承認済みmanifest、train・validation、Tokenizerの読取り。GPU側の出力は標準出力と専用一時領域の2本のFIFOに限る。checkpointの確定とログ保存は標準サンドボックス内で行う。外部通信、test本文の読取り、追加支出は対象外。

標準サンドボックスで私有一時領域を作り、同じシェルを開いたまま保存担当を起動する。表示した一時領域をGPU側コマンドにも使う。

```bash
cd /home/kenshin/projects/Claude_practice-261202/261202
umask 077
minilm_out=$(mktemp -d /tmp/claude-practice-261202-l2-gpu-XXXXXXXX)
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
printf '%s\n' "$minilm_out"
env CUDA_VISIBLE_DEVICES= PYTHONPATH="$PWD/src" PYTHONNOUSERSITE=1 \
  PYTHONDONTWRITEBYTECODE=1 TMPDIR="$minilm_out" XDG_CACHE_HOME="$minilm_out/cache" \
  "$minilm_python" -B -m minilm.checkpoint "$minilm_out" > "$minilm_out/writer.log" 2>&1 &
minilm_writer=$!
trap 'kill "$minilm_writer" 2>/dev/null || true; wait "$minilm_writer" 2>/dev/null || true' EXIT
```

`writer.log` に `MINILM_CHECKPOINT_READY` が出た後、単発承認で次を実行する。実行前に `261202/` から `sha256sum -c /tmp/claude-practice-261202-l2-loss-bfo8HEJL/L2-LOSS-SHA256SUMS` で修正版の照合を行う。他のGPU計算ジョブがある場合はスクリプトが停止する。

```bash
env CUDA_VISIBLE_DEVICES=0 PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 \
  PYTHONPATH="$PWD/src" TMPDIR="$minilm_out" XDG_CACHE_HOME="$minilm_out/cache" \
  OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 CUBLAS_WORKSPACE_CONFIG=:4096:8 CUDA_CACHE_DISABLE=1 \
  timeout --kill-after=5s 415s "$minilm_python" -B "$PWD/tools/l2_recheck.py" \
  --gpu --endpoint "$minilm_out"
```

機器全体のVRAMが85%以上、WSL availableメモリが3 GiB未満、温度が80℃以上、観測した電力が上限超過、またはSwap使用量が変化した場合は停止する。電力が取得できない場合は未測定として記録する。終了コード、標準出力、時刻、承認対象のコマンドと権限、チェックサムを標準シェルで保存し、保存担当を停止する。承認原本や権限の失効を確認できなかった場合はそのまま記録する。

CPU側は専用venvで `pytest -q -ra tests/test_resume.py` を実行する。照合スクリプトの `--cpu-check` は同じFIFOと保存担当を使い、5分計測の代わりに定常2更新で経路を確認する。CPUの速度はGPU見積もりに用いない。

## 承認範囲での実行結果

2026-12-03 JST、単発承認の1回を実行した。G3.2でCUDAの損失演算が決定論モードに対応していないため終了コード1で停止した。G3.3の定常性能計測とG3.4のGPU停止・再開試験は未実施。[実行の判定と実測](acceptance.md#g32g34のgpu再確認結果)

候補構成はFP32、系列長128、microbatch 4、勾配蓄積2のまま。1周182,002有効token、100万token相当で約5.49周。定常tokens/s、GPUでの評価・保存・復元の時間が得られていないため、本学習の所要時間は算出できない。記載したCPU checkpoint容量は準備段階の実測値。

このGPU実行には修正前のコードを使った。原ログと承認の記録を保全した。[証跡](../work_log.md#g32g34のgpu再確認)

## 損失演算の修正後

`log_softmax` と `gather` で有効位置の負の対数尤度を計算するよう修正した。固定venvのCPUで旧実装との数値同等性を確認した。試験スクリプトは損失演算の事前確認から保存・再開までCPUで実行した。GPUでの実行結果は新しい単発承認後に記録する。[CPUの受入記録](acceptance.md#cuda損失演算の修正とcpu再検証)

## 修正版のGPU再確認と本学習の予算

修正版で単発再確認を実行し、損失演算の事前確認、G3.2、G3.3、G3.4が合格した。[数値・資源・checkpointの実測](acceptance.md#修正版のgpu再確認)

固定のサンプル順と各系列の有効予測数から、100万有効tokenまでに1,345更新、validation 13回、checkpoint保存15回（開始時・100更新ごと・停止時）と見積もった。見積もりではCPUでサンプル順と長さを集計した。モデルの更新は行っていない。

| 項目 | 見積もりと根拠 |
|---|---|
| 更新 | 約76.9秒。100万有効tokenを実測13,009.68有効token/秒で換算 |
| 評価 | 約7.7秒。validation 13回×実測0.590秒 |
| 保存 | 約6秒。15回×実測0.397秒 |
| 経過時間と占有枠 | 更新・評価・保存の計約90.5秒。GPU再確認全体から定常区間・評価・保存を除いた22.7秒を起動などの余裕に使い、約2分と見積もる。GPU占有枠は変動を見込んで3分を推奨 |
| 機器と容量 | RTX 5070 Ti 1台、同時1ジョブ。VRAMは機器全体の85%未満、WSL availableメモリは3 GiB以上。checkpointは実測約59.23 MiB/件。1件80 MiB、2世代と保存途中の領域を含め320 MiBを用意し、WSL・Windowsの空き50 GiBを確保する |
| 設定と費用 | [固定pilot設定](../configs/pilot.json)のFP32、系列長128、microbatch 4、勾配蓄積2、AdamW。1周182,002有効token、約5.49周。追加支出0円 |

本学習は100万有効tokenまたは開始から2時間の早い方で停止し、停止要求は更新境界で扱う。非有限値、OOM、保存容量不足のときは最後の確定版を保持する。資源監視の閾値は今回と同じで、温度80℃以上、電力の上限超過、Swap使用量の変化でも停止対象とする。

`minilm.train` には学習ループがあり、本学習用のCLIは未実装。起動コマンドと資源監視を試験したうえで、固定設定・保存先・停止条件を明示した個別学習枠を承認対象とする。本学習は未開始。

## 本学習の単発起動

以下は2026-12-03 JSTに実行した本学習の手順。承認枠は使用済み。レビュー後の保存と復元の手順は末尾に記録する。[レビュー後の世代管理と待機時間](#レビュー後の世代管理と待機時間)

本学習用の入口は `minilm.pilot`。GPU再確認時の `minilm.train`、モデル、損失、設定、保存処理をそのまま使う。合格時の16件のハッシュを [GPU再確認時の一覧](../configs/l2-gpu-recheck.sha256) に固定した。[起動用の一覧](../configs/l2-launch.sha256) は追加した起動コード、シェル、合格時の一覧、合格時のコードが読み込む合成文モジュールを固定する。起動用一覧のSHA-256は `d75c70b61a00c9ec45f139e0ab5e75083994b8a958597446e5630f6d641f514b`。

### 承認後の実行順

1. 標準サンドボックスで次を実行し、起動用一覧、GPU再確認済みのファイル、入力、空き容量を照合する。保存係は `writer_ready` を出力する。収集係は専用FIFOから `training.log` に書き込む。

   ```bash
   set -euo pipefail
   cd /home/kenshin/projects/Claude_practice-261202/261202
   umask 077
   endpoint=/tmp/claude-practice-261202-l2-pilot-GF4YgbgI
   pilot_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
   export CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src"
   export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
   printf '%s\n' 'd75c70b61a00c9ec45f139e0ab5e75083994b8a958597446e5630f6d641f514b  configs/l2-launch.sha256' | sha256sum -c -
   sha256sum --strict -c configs/l2-launch.sha256
   sha256sum --strict -c configs/l2-gpu-recheck.sha256
   "$pilot_python" -B -m minilm.pilot --preflight --config configs/pilot.json --endpoint "$endpoint"
   "$pilot_python" -B -m minilm.pilot --writer --endpoint "$endpoint" > "$endpoint/writer.log" 2>&1 &
   writer_pid=$!
   for ((i = 0; i < 80; i++)); do
     [[ -p "$endpoint/run.fifo" ]] && break
     kill -0 "$writer_pid" || break
     sleep .1
   done
   test -p "$endpoint/run.fifo"
   cat "$endpoint/run.fifo" > "$endpoint/training.log" &
   collector_pid=$!
   ```

2. 前項がすべて成功したことを確認し、RTX 5070 Ti 1台で次のコマンドを1回だけ実行する。権限は固定venv、対象コード・設定、承認済みmanifest・train・validation・Tokenizerの読取り、GPUアクセス、専用FIFOへの入出力。ログとcheckpointは標準サンドボックス内の保存係が書く。ネットワーク通信と追加支出は承認範囲外。

   ```bash
   /bin/bash /home/kenshin/projects/Claude_practice-261202/261202/tools/l2_pilot_gpu.sh /tmp/claude-practice-261202-l2-pilot-GF4YgbgI
   ```

3. 標準サンドボックスで収集を終え、起動係の終了コードと `training.log` の開始・終了時刻を記録する。保存係を停止し、確定版 `production/last.pt` と `production/previous.pt` の容量・SHA-256を記録して、ログの確定記録と照合する。確定版がある場合は次のコマンドでCPUへの復元を確認する。CUDA乱数は保存状態の形式を確認し、GPUでの復元はG3.4の証跡を参照する。GPU起動前に取り消した場合や、FIFOが開かれる前に起動が失敗した場合は収集係も停止する。

   ```bash
   "$pilot_python" -B -m minilm.pilot --verify-checkpoint --config configs/pilot.json --endpoint "$endpoint"
   ```

### 学習と停止の条件

- seed 261204からモデルを初期化し、重み・optimizer・schedulerの読込みを行わずに開始する。開始時の更新・有効token・optimizer状態は0。GPU再確認の3,903,538有効tokenは予備実験の記録に置く。本学習の有効予測を0から集計する。採用設定はFP32、系列長128、microbatch 4、勾配蓄積2、実効batch 8系列、AdamW。評価と定期保存は100更新ごと。評価はvalidation 247系列に限り、test本文はL3の最終評価まで開かない。
- 次の更新で100万有効tokenを超える場合は更新を行わず、最終確定版を保存する。学習プロセスの起動から165秒で新規更新を終了し、保存に移る。外側の `timeout` が170秒でTERM、180秒でKILLを送る。2時間の絶対上限も固定設定に保持する。時間切れは124、強制終了はシェルで137、資源異常・非有限値・OOM・容量不足は1。完了時は0。
- 起動前に他のGPU計算ジョブがあれば停止する。実行中は更新境界で約1秒ごとに資源を記録する。機器全体のVRAM 85%以上、WSL availableメモリ3 GiB未満、GPU温度80℃以上、表示電力上限超過、Swap使用量の変化、容量不足、監視値が確認できない場合は異常停止する。異常時は未保存の更新を確定せず、最後の確定版を保全する。計測点の間に発生した短い変化は観測できないことがある。
- WSLとWindowsに50 GiBの空きと320 MiBの保存枠を起動前に確保する。保存前に空きを再確認する。1世代80 MiBを上限に最新と直前の2世代を保持し、一時候補は最大1件。3件でも240 MiB以内で、猶予を含む320 MiBの保存枠に収まる。候補を検証してから確定版を切り替える。初回保存の確定前に停止した場合は保存版なしと記録する。
- GPU占有枠3分と追加支出0円の単発申請。採用構成の実測から100万有効tokenは約2分の見込み。起動監視、評価、保存を含む本学習の実時間は終了後に記録する。時間切れ後の延長や再実行には利用者の承認が必要。

## レビュー後の世代管理と待機時間

過去のGPU再確認時の一覧は証跡として保管する。レビュー修正版は [現在のファイル一覧](../configs/l2-active.sha256) と [起動用一覧](../configs/l2-launch.sha256) で照合する。現在の一覧のSHA-256は `9b5e19d6fc862ce71fc6721d7497d2d4eefd81316afb7676f4b0c1199d142d45`、起動用一覧は `36c3ba1331c307b9e8366d20b08f91a73c09227bd389c6c40095e16c98b4ffc4`。

### 容量不足・中断後の復元

- 新しい保存領域では `generations.json` の先頭が最新、2番目が直前のcheckpointのSHA-256。それぞれ `generation-<SHA-256>.pt` に対応する。復元はマニフェストを参照し、同名のファイルのSHA-256を照合する。マニフェストがない既存領域では `last.pt` と `previous.pt` を従来どおり読み取る。どちらの方式でもcheckpoint本体の形式は同じ。
- 候補の書込み、同期、SHA-256と形式の検証を済ませてから、候補のファイル名を確定する。2世代を指すマニフェストを原子的に置き換え、保存先ディレクトリを同期した後で旧世代を削除する。マニフェストの置換前に容量不足やプロセス中断が起きた場合は従来の2世代を参照する。置換直後に中断した場合は旧2世代のファイルも残る。復旧時は現在のマニフェストを基準にし、ディレクトリを同期してから参照されない候補を整理する。
- 復元だけを確認する場合は、標準サンドボックスで `--verify-checkpoint --config configs/pilot.json --endpoint <保存先>` を使用する。GPUの起動や学習は不要。マニフェストにあるファイルが欠けるかSHA-256が一致しない場合はエラーにし、未確定候補から選び直さない。保存を再試行する場合はWSL・Windowsの空きを回復してから行う。同じ内容を再度保存しても、同じSHA-256の世代を重複登録しない。
- 1世代80 MiB、確定済み2世代と候補1件で最大240 MiB。小さなマニフェスト類を含めて320 MiBの枠内。中断で候補が残った場合、次の書込みの前に整理する。今回の本学習checkpointは従来の名前のまま読取り専用で確認した。

### FIFO接続と終了

外側の `timeout` はログFIFOを開く前に開始する。FIFOの読取り側が現れなければ170秒でTERMを送る。接続後は起動用シェルを学習プロセスに置き換え、同じ制限時間に含める。FIFO待機を含む起動時点を基準に165秒で新規更新を停止し、170秒でTERM、180秒でKILLを送る。KILLは同じ実行グループの子プロセスにも届く。起動・終了時刻と終了コードは外側の標準出力、学習ログは専用FIFOから標準サンドボックス側で記録する。
