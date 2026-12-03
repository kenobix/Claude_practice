# MiniLM Lab

小規模なdecoder-only言語モデルを初期重みから学習し、データ分割、評価、テキスト生成をローカルで再現する実験です。[承認済み開発計画](../261130/plan_minilm_lab.md)を実装と受入の基準にします。

L0・L1は独立レビューを経て正式受入済みです。L2はGPU再確認に合格し、承認された本学習が100万有効tokenで完了しました。L2は独立レビューの指摘を修正し、正式受入を保留しています。[受入記録](docs/acceptance.md#l2本学習の実行結果)・[作業記録](work_log.md)・[再確認手順](docs/l2_recheck.md)

## L1の試験

[モデル設定](configs/l1.json)を固定し、専用venvで次を実行します。CPU試験はL0の承認済みtrainとTokenizerを使います。

```bash
cd 261202
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
minilm_tmp=$(mktemp -d /tmp/claude-practice-261202-l1-XXXXXXXX)
TMPDIR="$minilm_tmp" XDG_CACHE_HOME="$minilm_tmp/cache" \
  PYTHONNOUSERSITE=1 OMP_NUM_THREADS=2 MKL_NUM_THREADS=2 \
  "$minilm_python" -B -m pytest -q -s tests/test_model.py
```

入力は `torch.long` の文書内token IDと、その位置が有効かを示す真偽値maskです。paddingを含む入力にはmaskを渡します。位置番号は有効なtokenにだけ順に振ります。損失は入力と次のtokenがともに有効な組で集計します。[GPU照合手順](docs/l1_gpu.md)

## L0の再現

G1で作成した専用venvを使います。worktreeのルートから次を実行します。初回に作ったseedファイルはGit管理外の `data/l0-seeds.json` にあり、実施済みの結果を再現するときはそのファイルを使います。新しいseedでの実行は別のコーパスになります。

```bash
cd 261202
umask 077
minilm_python="$HOME/.local/share/claude-practice/g1/261202/venv/bin/python"
minilm_tmp=$(mktemp -d /tmp/claude-practice-261202-replay-XXXXXXXX)
export TMPDIR="$minilm_tmp" XDG_CACHE_HOME="$minilm_tmp/cache"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
export RAYON_NUM_THREADS=1

"$minilm_python" -B -m pytest -q tests/test_data.py tests/test_tokenizer.py

# 既存のデータを保全するため、新規の出力先で再現する。
mkdir -p artifacts
"$minilm_python" -B -m minilm.data \
  --config configs/l0.json --seed-file data/l0-seeds.json --output data/l0-replay
"$minilm_python" -B -m minilm.tokenizer \
  --config configs/l0.json --train data/l0-replay/train/documents.jsonl \
  --output artifacts/l0-tokenizer-replay.json --compare-reference
```

基準コーパスは `data/l0-v1/`、基準Tokenizerは `artifacts/l0-tokenizer-v1.json` に保存しました。再現時はmanifest、summary、各splitのJSONL、TokenizerのSHA-256を作業記録と照合します。seed、コーパス、Tokenizer、学習出力はGit管理外に置きます。実行ログと一時キャッシュには企画専用の一時領域を使います。[G1の運用手順](../261130/g1_environment_runbook.md#実運用と後続工程)

## データとTokenizer

`manifest.jsonl` は本文を省き、文書ID、取得版、利用範囲、正規化方式、ハッシュ、重複グループ、splitを記録します。本文は `train/documents.jsonl`、`evaluation/validation/documents.jsonl`、`evaluation/test/documents.jsonl` に分けます。Tokenizerの学習コマンドにはtrainのファイルだけを渡します。

学習コマンドはtrainファイルと同じデータセットのルートにある `manifest.jsonl` を読み、両ファイルを承認済みの固定SHA-256と照合します。照合済みのtrainのバイト列から読み取った本文を学習に使います。どちらかのSHA-256が異なる場合は学習前に停止します。

本文は改行をLFにそろえ、NFCに正規化します。重複判定では別にNFKC、casefold、空白の圧縮を適用します。完全一致、文字5-gram集合のJaccard類似度が4/5以上の文書、同一原文の派生文書をグループにまとめます。グループIDとsplit用seedから80/10/10の比率を目安に割り当てます。

TokenizerはASCII空白の連続と、それ以外の文字の連続を別々に処理します。UTF-8の全256バイトを初期語彙に含めます。所定の頻度で同点のpairはIDの昇順で選び、予約文字列も本文に含まれる場合は通常の文字として符号化します。
