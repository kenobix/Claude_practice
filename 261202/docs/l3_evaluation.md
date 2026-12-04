# L3の評価条件

評価対象は承認済みの自作合成文。結果の解釈は同じ生成器の分布内に限る。最終Testは利用者の個別承認を得て1回実行した。[最終Testの受入記録](acceptance.md#l3の最終test評価)・[承認済み開発計画](../../261130/plan_minilm_lab.md#比較の目的と最終testの扱い)・[Validation結果](acceptance.md#l3のvalidation評価と最終test準備)

## 評価前に固定した条件

| 項目 | 固定値 |
|---|---|
| 選択 | Validation平均NLLが低いcheckpointを採用。完全に同値なら1,300更新版。初期重み、Unigram、Testは選択に使わない |
| 初期重み | seed 261204、G1固定PyTorch、CPU FP32、採用済みDecoderLMの初期化、5,167,872パラメータ、学習0更新 |
| Unigram | 承認済みtrainの182,002有効予測だけを数える。Laplace加算1を同じ出力語彙1,419 IDすべてに加える。分母は183,421。BOSとpaddingの観測度数は0 |
| 評価位置 | 同じByte BPE、文書ごとにBOSとEOS。L2と同じ長さ128の窓で境界の1 tokenを共有する。文書間の予測、paddingと対象外の位置を数えず、EOSを数える |
| 指標 | モデルのforwardはFP32。対象位置のNLLをFP64で合算し、有効予測数で割る。Perplexityは `exp(総NLL / 有効予測数)`。ゼロ分母・非有限値・SHA-256不一致はエラー。CPU参照は対象行に限った `cross_entropy` の総和 |
| Test合格条件 | 採用checkpointの平均Test lossが初期重みより厳密に低いこと。Unigramとの差は参考値。Test結果でモデルや条件を選び直さない |
| 固定生成例 | `At the library,`、`A traveler found a small lantern.`、`Before the rain began,`。採用モデル、BOSからのCPU FP32 greedy、同点は最小ID、paddingとBOSを除外。各例はEOS・最大32新規token・context 256のいずれかで停止。IDとUTF-8復号結果をローカルに保存する。入力はここで固定した文のみ |
| 時間・資源 | CPU 1プロセス、演算2スレッド、interop 1。55秒でTERM、5秒の猶予後にKILL。最大RSS 2 GiB、WSL available 3 GiB以上、Swap使用量の変化で停止。ログは専用一時領域、追加支出0円 |

[評価設定](../configs/l3.json) のSHA-256は `4cc58ce5641f099c31354238f23f68ed9a6e1c3f556ddae67598d860a79d9a25`。作成時刻とハッシュをValidation評価前に保存した。

## 最終評価に使う固定版

| 対象 | SHA-256 |
|---|---|
| 採用した1,345更新版 `last.pt` | `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c` |
| 初期モデルのパラメータ指紋 | `709dbe566e792331401c6d4b636f18898c10d025766d587098c06bd58b77a05f` |
| Unigramの度数指紋 | `02965a7e494eed0188b182aaf672fc09a9d3573fab18af797cb62214454f3e55` |
| 評価コード `evaluate.py` | `a111661090214bf332c71c16a057a765febf8fdf9f5d000a3d5c731d1259f461` |
| Tokenizer | `9212bc52f53e927e1e4c64a09587d49b7eb683f2dfce739b5df5fc10f7e8bb6f` |
| manifest | `773e2904e9c6fe4d34e3512d284b643299d4843172344aeb6c29b8b9d01d3f61` |
| train | `b4ca2143363c61e3d72c67511187313c258bcd012a2129137cccb9306c5fb682` |
| Validation | `76eb73a34e0dbbc022d3e9cd79b5a7003416a77f8afac04a8e6d3814ee1644e3` |
| Test・255文書、L0の既存記録 | `596d9b571fbec4b4afade4e387bd9c60defded8fa890c04e05a5290f6ffb8dd6` |
| 最終条件 `frozen-test.json` | `c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab` |

凍結ファイルは採用モデル、初期重み・Unigram・採用重みの指紋、入力と依存コードのSHA-256、Python・PyTorchの版、合格条件を含む。TestのハッシュはL0記録から転記し、本文は個別承認後の単発実行時に照合した。

## 個別承認後の単発実行

承認対象はCPUでの最終評価1回、Test本文255文書の読取り、上記3モデルの比較、固定生成例3件の記録。Testを開く前に凍結ファイルと全条件を照合し、専用一時領域に開始記録を排他的に作成する。実行を中断した場合も開始記録を保全し、再評価には利用者の判断を求める。ログと生成例はローカルに保存する。

```bash
set -euo pipefail
set -o noclobber
cd /home/kenshin/projects/Claude_practice-261202/261202
umask 077
export CUDA_VISIBLE_DEVICES='' PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/src"
export OMP_NUM_THREADS=2 MKL_NUM_THREADS=2
run=/tmp/claude-practice-261202-l3-X3LhdhF7
checkpoints=/tmp/claude-practice-261202-l2-pilot-GF4YgbgI/production
/usr/bin/time -o "$run/final-test.time" -f 'elapsed=%e user=%U system=%S rss_kib=%M exit=%x' \
  /usr/bin/timeout --kill-after=5s 55s "$HOME/.local/share/claude-practice/g1/261202/venv/bin/python" \
  -B -m minilm.evaluate --run "$run" --checkpoints "$checkpoints" --split test \
  --confirm-test c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab > "$run/final-test.jsonl" 2>&1
```
