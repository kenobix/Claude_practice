# L4の生成とCPU測定

採用した1,345更新版のDecoderLMをCPU FP32で動かし、KV Cacheの有無で生成と計算量を比較した。採用checkpointのSHA-256は `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c`。Tokenizer、モデル構成と重み、固定生成条件はL3の凍結記録と照合した。推論に使う本文は固定プロンプトの3件だけで、学習・評価コーパスは読み込まない。[承認済み開発計画](../../261130/plan_minilm_lab.md#工程と合格条件)・[L3で固定した条件](l3_evaluation.md#評価前に固定した条件)

## 生成と停止

- 文字列は承認済みByte BPEで符号化して先頭にBOSを付ける。空文字列からはBOSだけで開始する。IDの直接入力では、先頭のBOSと後続の本文IDを検査する。
- CPU FP32の参照版は各ステップで `DecoderLM.forward` に現在の文脈を渡す。Greedyの候補はEOSと本文ID。同点では最小IDを選ぶ。EOSで終了した場合、EOSは返す本文IDに含めない。
- 生成上限かcontext上限に達した系列は停止する。両上限に同じtokenで達した場合の理由は生成上限。context上限ちょうどの入力には追加せず、長すぎる入力は拒否する。入力と要求生成長の和が上限を超える場合はcontext上限まで生成する。
- KV Cacheはprefillで全層のKeyとValueを確保・保存する。decodeは行ごとの次の位置に新しいKeyとValueを追記し、占有済みの有効キーを参照する。混在長batchは右paddingと有効行のmaskを使う。停止した系列には追記しない。初期化前のdecode、二重prefill、不正なmask、容量超過はエラー。再利用には明示的にresetする。
- `model.py` のforwardと重み形式を保全した。キャッシュ経路は同じ投影・正規化・MLPモジュールを使う。元のforwardとキャッシュ経路の演算順を変える場合は、全位置の照合を再実施する。

## 再現手順

G1の固定venvと保全済みL3のローカル成果物を使う。空の専用ディレクトリを作り、計測の全試行値と固定生成例をGit管理外に保存する。

```bash
cd 261202
umask 077
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
run=$(mktemp -d /tmp/claude-practice-261202-l4-XXXXXXXX)
archive="$PWD/artifacts/l3-review-20261204"
export CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 RAYON_NUM_THREADS=1
export TMPDIR="$run" XDG_CACHE_HOME="$run/cache"
"$minilm_python" -B -m pytest -q
export PYTHONPATH="$PWD/src"
/usr/bin/time -o "$run/bench.time" -f 'elapsed=%e user=%U system=%S rss_kib=%M exit=%x' \
  /usr/bin/timeout --kill-after=5s 115s "$minilm_python" -B -m minilm.generate \
  --config configs/bench.json --run "$run" --l3-run "$archive/l3" \
  --checkpoints "$archive/checkpoints" > "$run/bench-summary.json" 2> "$run/bench.stderr"
```

## 数値照合

FP32の許容差は `atol=1e-5`、`rtol=1e-4` とし、2026-12-04 09:49:45 JSTに、L4のCPU試験に先立って[測定設定](../configs/bench.json)を固定した。合成fixtureでは明示した位置でEOSを出し、無効位置、上限に達した行、他の行への影響、reset後の一致、許容差を超えた場合の拒否を試験した。

採用重みでは、キャッシュありのprefillと逐次decodeの全有効位置を、同じ系列を1件ずつ入力した参照forwardと比較した。固定3例と測定用入力を合わせた836位置、各位置1,419個のlogitsがすべて合格。最大絶対差は `5.48363e-6`、各logitの許容幅に対する差の最大比は21.28%。採用モデルで観測したGreedy候補の上位2件の最小差は `0.00196505`。固定3例はキャッシュあり・なし、単独・混在長batch、L3の参照生成で返すIDと停止理由が一致した。測定用入力でもキャッシュの有無でIDと停止理由が一致した。

## CPU性能

AMD Ryzen 7 7700、WSL2、CPU演算2スレッド、interop 1、FP32。キャッシュ有無ごとに別プロセスを使い、各条件でウォームアップ3回と計測10回を実施した。入力長はBOS込み。L3の各固定プロンプトのトークン列を繰り返して長さをそろえた。各行は32 tokenを生成した。表は10回の中央値。tokens/sは全行の生成token数を総時間で割った値の中央値で、高速化倍率はその比。RSSは各プロセスの最大値で、checkpointの読込み時も含む。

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

証跡はGit管理外の `261202/artifacts/l4-cpu-20261204/` に保全した。照合には `L4-CODE-SHA256SUMS`、`EVIDENCE-SHA256SUMS`、`cpu-regression.xml`、`bench-summary.json`、各条件の全試行値、固定生成例の原ログを使う。L3で固定したモデルとTokenizerの不変性、prefillとdecodeの各位置の誤差、混在長batchの有効位置、測定分母と集計の一致を確認する。Test評価の追試は対象外。

CPUで計画のL4合格条件を満たした。GPU性能と別dtypeの誤差は未測定。計画のL4合格条件にはGPUでの性能値がないため、今回の判定にGPU測定は不要。近いlogitsが別環境で異なる順位になる可能性（R21）と、固定例数および同一の合成文生成器の分布に限った生成評価の制約は残る。[R21](../../261130/risk_register.md)
