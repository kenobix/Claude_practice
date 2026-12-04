# L4の生成とCPU測定

採用した1,345更新版のDecoderLMをCPU FP32で動かし、KV Cacheの有無で生成と計算量を比較した。採用checkpointのSHA-256は `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c`。Tokenizer、モデル構成と重み、固定生成条件はL3の凍結記録と照合した。推論に使う本文は固定プロンプトの3件だけで、学習・評価コーパスは読み込まない。[承認済み開発計画](../../261130/plan_minilm_lab.md#工程と合格条件)・[L3で固定した条件](l3_evaluation.md#評価前に固定した条件)

## 生成と停止

- 文字列は承認済みByte BPEで符号化して先頭にBOSを付ける。空文字列からはBOSだけで開始する。IDの直接入力では、先頭のBOSと後続の本文IDを検査する。
- CPU FP32の参照版は各ステップで `DecoderLM.forward` に現在の文脈を渡す。Greedyの候補はEOSと本文ID。同点では最小IDを選ぶ。EOSで終了した場合、EOSは返す本文IDに含めない。
- 生成上限かcontext上限に達した系列は停止する。両上限に同じtokenで達した場合の理由は生成上限。context上限ちょうどの入力には追加せず、長すぎる入力は拒否する。入力と要求生成長の和が上限を超える場合はcontext上限まで生成する。
- KV Cacheはprefillで全層のKeyとValueを確保・保存する。decodeは行ごとの次の位置に新しいKeyとValueを追記し、占有済みの有効キーを参照する。混在長batchは右paddingと有効行のmaskを使う。停止した系列には追記しない。初期化前のdecode、二重prefill、不正なmask、容量超過はエラー。再利用には明示的にresetする。
- `model.py` のforwardと重み形式を保全した。キャッシュ経路は同じ投影・正規化・MLPモジュールを使う。元のforwardとキャッシュ経路の演算順を変える場合は、全位置の照合を再実施する。

## 再現手順

### GitHubから取得するコード

Draft PR #17のブランチを取得し、確定版のCPU性能を再現する場合は、レビュー済みコミットを検証用の作業ツリーにチェックアウトする。以下のコマンドはその作業ツリーのルートから実行する。

```bash
git fetch origin feat/minilm-lab
git worktree add --detach ../Claude_practice-261202-repro d8c54c683b3cd8e746e3db604706b1c9dded3385
```

GitHubからは実装、設定、テストコードと文書を取得できる。Pythonと依存パッケージには[ローカルのG1固定venv](../README.md#環境と再現手順)を使う。検証にはPython 3.12.3、PyTorch `2.15.0+cu132`、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3を使用した。

### ローカル成果物の配置

保全元は既存のMiniLM Lab作業ツリーの `261202/artifacts/final-review-20261204/`。表の配置先は検証用作業ツリーの `261202/` からの相対パス。承認済みのファイルをコピーし、実行前に `sha256sum` で表の値と照合する。すでに配置済みのファイルも照合する。

| 成果物 | 保全元からの相対パス | 配置先 | 固定SHA-256 | 使用する手順 |
|---|---|---|---|---|
| Tokenizer | `l0/inputs/artifacts/l0-tokenizer-v1.json` | `artifacts/l0-tokenizer-v1.json` | `9212bc52f53e927e1e4c64a09587d49b7eb683f2dfce739b5df5fc10f7e8bb6f` | 全CPU回帰・性能測定 |
| manifest | `l0/inputs/data/l0-v1/manifest.jsonl` | `data/l0-v1/manifest.jsonl` | `773e2904e9c6fe4d34e3512d284b643299d4843172344aeb6c29b8b9d01d3f61` | 全CPU回帰 |
| train本文 | `l0/inputs/data/l0-v1/train/documents.jsonl` | `data/l0-v1/train/documents.jsonl` | `b4ca2143363c61e3d72c67511187313c258bcd012a2129137cccb9306c5fb682` | 全CPU回帰 |
| 採用checkpoint（1,345更新） | `l3/checkpoints/last.pt` | `artifacts/l3-review-20261204/checkpoints/last.pt` | `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c` | 性能測定 |
| L3凍結条件 | `l3/l3/frozen-test.json` | `artifacts/l3-review-20261204/l3/frozen-test.json` | `c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab` | 性能測定 |

全CPU回帰では、承認済みtrainを使うL1の小規模過適合試験がmanifestとTokenizerを読む。性能測定はTokenizer、採用checkpoint、凍結条件を読み込む。どちらの手順にもValidationや最終Testの本文は不要。凍結ファイルは条件とハッシュの記録。

承認範囲は指定の自作合成文と学習済み成果物のローカル利用。コーパス、Tokenizer、学習済み重み、checkpoint、原ログ、生成例原文はGit管理外に保管し、公開・外部送信には別途承認が必要。最終Testは個別承認済みの単発評価で完了している。[データの承認範囲](data_candidates.md#承認する利用範囲)

### 全CPU回帰試験の実行条件

2026-12-04の138件のCPU回帰で使った条件。GPUを隠し、OMPとMKLは2スレッド、Rayonは1スレッド。専用の一時領域にJUnit XMLと計時を保存する。115秒でTERMを送り、5秒の猶予後にKILLする。各テストの小さなCPU fixtureを含む。今回の限定修正では保存済みの回帰結果を参照する。

```bash
set -euo pipefail
cd 261202
umask 077
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
run=$(mktemp -d /tmp/claude-practice-261202-regression-XXXXXXXX)
export CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 RAYON_NUM_THREADS=1
export TMPDIR="$run" XDG_CACHE_HOME="$run/cache"
/usr/bin/time -o "$run/cpu-regression.time" -f 'elapsed=%e user=%U system=%S rss_kib=%M exit=%x' \
  /usr/bin/timeout --kill-after=5s 115s "$minilm_python" -B -m pytest -q -r a \
  --junitxml="$run/cpu-regression.xml" > "$run/cpu-regression.log" 2>&1
```

### CPU推論性能測定の実行条件

CPU FP32、演算2スレッド、interop 1、入力長32 × batch 1と128 × batch 4、各行32生成token。キャッシュ有無を別プロセスで実行し、各条件でウォームアップ3回後に10回測定して中央値を取る。実行上限120秒、最大RSS 2 GiB、WSL availableメモリ3 GiB以上、Swap使用量は一定、追加支出0円。測定コードは実行中の観測点で時間とメモリの上限を検査する。固定生成例と全位置logitsの照合は測定コマンドに含まれる。

```bash
set -euo pipefail
cd 261202
umask 077
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
archive="$PWD/artifacts/l3-review-20261204"
run=$(mktemp -d /tmp/claude-practice-261202-l4-XXXXXXXX)
export CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 RAYON_NUM_THREADS=1
export TMPDIR="$run" XDG_CACHE_HOME="$run/cache" PYTHONPATH="$PWD/src"
awk '/^MemAvailable:/{print; exit !($2 >= 3145728)}' /proc/meminfo > "$run/mem-before.txt"
record_hashes() {
  sha256sum src/minilm/*.py configs/*.json pyproject.toml \
    artifacts/l0-tokenizer-v1.json "$archive/l3/frozen-test.json" "$archive/checkpoints/last.pt"
}
record_hashes > "$run/before.sha256"
status=0
/usr/bin/time -o "$run/bench.time" -f 'elapsed=%e user=%U system=%S rss_kib=%M exit=%x' \
  /usr/bin/timeout --kill-after=5s 115s "$minilm_python" -B -m minilm.generate \
  --config configs/bench.json --run "$run" --l3-run "$archive/l3" \
  --checkpoints "$archive/checkpoints" > "$run/bench-summary.json" 2> "$run/bench.stderr" || status=$?
record_hashes > "$run/after.sha256"
cmp "$run/before.sha256" "$run/after.sha256"
test "$status" -eq 0
```

全試行値、固定生成例、計時、ハッシュの記録は専用領域に保管する。

## 数値照合

FP32の許容差は `atol=1e-5`、`rtol=1e-4` とし、2026-12-04 09:49:45 JSTに、L4のCPU試験に先立って[測定設定](../configs/bench.json)を固定した。合成fixtureでは明示した位置でEOSを出し、無効位置、上限に達した行、他の行への影響、reset後の一致、許容差を超えた場合の拒否を試験した。

採用重みでは、キャッシュありのprefillと逐次decodeの全有効位置を、同じ系列を1件ずつ入力した参照forwardと比較した。固定3例と測定用入力を合わせた836位置、各位置1,419個のlogitsがすべて合格。最大絶対差は `5.48363e-6`、各logitの許容幅に対する差の最大比は21.28%。採用モデルで観測したGreedy候補の上位2件の最小差は `0.00196505`。固定3例はキャッシュあり・なし、単独・混在長batch、L3の参照生成で返すIDと停止理由が一致した。測定用入力でもキャッシュの有無でIDと停止理由が一致した。

## CPU性能

2026-12-04 JSTにレビュー済みHEAD `d8c54c683b3cd8e746e3db604706b1c9dded3385` で1回測定した。前回と同じ測定設定と採用モデルを使った。原ログ4条件・40試行から中央値と速度比を再計算した。

| 入力長 × batch | KV Cache | Prefill ms | TTFT ms | TPOT ms | tokens/s | 総時間 ms | 最大RSS KiB | 高速化 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 32 × 1 | なし | 3.37 | 3.57 | 4.46 | 225.44 | 141.94 | 831,796 | 基準 |
| 32 × 1 | あり | 3.04 | 3.19 | 1.29 | 736.18 | 43.47 | 832,400 | 3.27倍 |
| 128 × 4 | なし | 24.94 | 25.24 | 28.93 | 138.57 | 923.72 | 832,052 | 基準 |
| 128 × 4 | あり | 25.71 | 25.97 | 2.86 | 1,107.59 | 115.59 | 832,412 | 7.99倍 |

測定全体は32.06秒、最大RSS 903,176 KiB。WSL availableメモリの最小観測値は12,503,180 KiB、Swapは0 KiB。GNU timeの終了記録は0で、4プロセスの試行値と集計が一致した。端末回収応答は1で、理由は未確認。

### 前回のCPU性能測定

初回・再測定ともAMD Ryzen 7 7700、WSL2、CPU演算2スレッド、interop 1、FP32。キャッシュ有無ごとに別プロセスを使い、各条件でウォームアップ3回と計測10回を実施した。入力長はBOS込み。L3の各固定プロンプトのトークン列を繰り返して長さをそろえた。各行は32 tokenを生成した。表は10回の中央値。tokens/sは全行の生成token数を総時間で割った値の中央値で、高速化倍率はその比。RSSは各プロセスの最大値で、checkpointの読込み時も含む。

| 入力長 × batch | KV Cache | Prefill ms | TTFT ms | TPOT ms | tokens/s | 総時間 ms | 最大RSS KiB | 高速化 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 32 × 1 | なし | 3.72 | 3.93 | 4.72 | 213.40 | 149.96 | 832,220 | 基準 |
| 32 × 1 | あり | 3.27 | 3.42 | 1.58 | 613.03 | 52.26 | 832,112 | 2.87倍 |
| 128 × 4 | なし | 27.82 | 28.12 | 32.12 | 124.89 | 1,024.87 | 832,360 | 基準 |
| 128 × 4 | あり | 26.89 | 27.15 | 2.90 | 1,094.97 | 116.90 | 832,180 | 8.77倍 |

Prefillは行の整形と最初のforwardを含み、キャッシュありでは割当ても含む。TTFTは生成呼出しから最初の選択まで、TPOTは初回から最後の選択までの時間を後続の31回で割った値。総時間は結果の組み立てまでを含む。Tokenizerの読込み・符号化とモデルの読込みは各試行の計時範囲外。RSSのピークは各プロセスとも生成開始前にも観測されており、表のRSS差からキャッシュ固有のメモリ差は推定できない。

KVの理論容量は `2 × 層数6 × batch × 1行の確保枠 × 幅256 × FP32の4バイト`。テンソルの実ストレージ容量は両条件で理論値に一致した。キャッシュなしのKV領域は0バイト。表はテンソルの値を格納する領域で、一時演算、重み、アロケータの管理領域を含まない。

| 入力長 × batch | 1行の確保枠 | 理論容量 | 実ストレージ |
|---|---:|---:|---:|
| 32 × 1 | 64 | 786,432 B | 786,432 B |
| 128 × 4 | 160 | 7,864,320 B | 7,864,320 B |

## 固定3例

| 例 | 生成token数 | 停止 | EOS | UTF-8厳密復号 | 英単語trigramの再出現 | 途中の文末記号 |
|---|---:|---|---|---|---:|---:|
| 1 | 32 | 生成上限 | なし | 正常 | 0 | 1 |
| 2 | 32 | 生成上限 | なし | 正常 | 5 | 0 |
| 3 | 32 | 生成上限 | なし | 正常 | 0 | 2 |

英字の連続を単語として小文字にそろえ、連続する3語について初出を除く出現回数を数えた。全例で末尾に文末記号がなかった。今回の3例では自然なEOS終了や文章の完結性は確認できなかった。EOS停止の実装は合成fixtureで確認した。本文・生成ID・復号前のバイト列はローカル原ログに保全した。

## 独立レビューへの引継ぎ

再測定の証跡はGit管理外の `261202/artifacts/l4-cpu-final-20261204/` に保全した。`before.sha256` と `after.sha256` は同一で、生成コード、設定、Tokenizer、L3凍結条件、checkpoint 2世代を記録している。

| 対象 | 再測定前後で一致したSHA-256 |
|---|---|
| 確定版 `src/minilm/generate.py` | `82c24f8dd13fddf6ce93ea897853ea2f46d68fc2ec2b2d9255eddb2acbb2494d` |
| `src/minilm/inference_bench.py` | `bf84fbb8501837e416a116b4a44246c57505b6f1ce846e7482a1a03b7845768b` |
| `configs/bench.json` | `1dba55e960d0514817da9bd97d8c63c60104dcb14d7f15d74286183c88f467c8` |
| `configs/l1.json` | `0d0cb4c2bba51f4b2fd2bcb5b82c2b9cdf9cb79d0b0cf6a911922a86fb1cf0ae` |
| `configs/l3.json` | `4cc58ce5641f099c31354238f23f68ed9a6e1c3f556ddae67598d860a79d9a25` |
| `configs/pilot.json` | `4bfb618d6fd4bbdfca78637c7f63c60274d88780214afa82b55ab79a616e712c` |
| `before.sha256` と `after.sha256` | `7895ce2960b84b4d51d43b042dfc8123a90742d8e3140e21861543ac8840e906` |

Tokenizer、凍結条件、採用checkpointのSHA-256は[配置表](#ローカル成果物の配置)の固定値に一致した。保全した直前世代 `previous.pt` は `3ca3790c83f37ad637acaea83fbe5f4bd404de5fab16fc239cc6d8386d671619`。

再測定の `bench-summary.json` のSHA-256は `e56c597eceb7df4613a6c4c99dcb86ff7e798c96cf6759cbbc4eab0f4dc15d4c`。`EVIDENCE-SHA256SUMS` は `018d8337d4bd9357261768101e5b42318ce557313f024d97992bd8be905dae45`。実行記録、各条件の試行値、再集計、保全の前後照合を含む。

前回の証跡はGit管理外の `261202/artifacts/l4-cpu-20261204/` に保全した。照合には `L4-CODE-SHA256SUMS`、`EVIDENCE-SHA256SUMS`、`cpu-regression.xml`、`bench-summary.json`、各条件の全試行値、固定生成例の原ログを使う。L3で固定したモデルとTokenizerの不変性、prefillとdecodeの各位置の誤差、混在長batchの有効位置、測定分母と集計の一致を確認する。Test評価の追試は対象外。

CPUで計画のL4合格条件を満たした。GPU性能と別dtypeの誤差は未測定。計画のL4合格条件にはGPUでの性能値がないため、今回の判定にGPU測定は不要。近いlogitsが別環境で異なる順位になる可能性（R21）と、固定例数および同一の合成文生成器の分布に限った生成評価の制約は残る。[R21](../../261130/risk_register.md)
