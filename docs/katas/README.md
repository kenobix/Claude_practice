# 既存プロダクトの実装演習

9件の演習をPython標準ライブラリだけで試せます。実装するのは各ディレクトリの `kata.py`。初期状態では、未実装箇所があるため採点は失敗します。各ページの入力例とヒントを使い、必要に応じて解答と既存実装を参照できます。

| 演習 | 実装する部分 |
| --- | --- |
| [自動微分](autodiff/README.md) | グラフを逆順に処理し、共有辺の勾配を足す |
| [検索](search/README.md) | 転置索引、BM25、同点を含むTop-k |
| [ストリーム処理](stream/README.md) | イベント時刻の窓、watermark、重複排除 |
| [追記ログの復旧](kv-log/README.md) | CRC、連番、索引の再構築、不完全な末尾 |
| [状態遷移の検証](verification/README.md) | 不変条件、有限探索、最短の反例 |
| [AttentionとKV Cache](minilm/README.md) | 因果マスク、順伝播、キャッシュへの追記 |
| [分散KV・Raft](raft-kv/README.md) | 投票条件、現在任期の確定、ログの競合修復 |
| [CPU推論](cpu-inference/README.md) | 分岐した値の最終利用、チャネル単位のint8量子化 |
| [SQL実行器](sql-executor/README.md) | 重複を保つハッシュ結合、等値索引、走査方式の選択 |

例として、自動微分の採点を実行します。各演習のディレクトリに移動すれば同じコマンドを使えます。

```bash
cd docs/katas/autodiff
python3 -B -m unittest discover -v
KATA_IMPL=solution python3 -B -m unittest discover -v
```

前者は `kata.py`、後者は `solution.py` を採点します。製品コードを編集する必要はありません。リポジトリのルートで `python3 -B docs/katas/verify.py` を実行すると、全解答の合格、未実装コードの失敗、意図的に誤らせた実装の失敗をそれぞれ確認できます。採点基準は公開試験の全件合格です。入力は合成例で、DB原本、学習済みの重み、GPU、外部サービスは使いません。
