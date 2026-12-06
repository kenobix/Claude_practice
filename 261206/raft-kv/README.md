# 分散KV・Raftシミュレーター

固定3ノードの選挙、ログ複製、PUT・DELETEを、仮想時刻のイベントとして実行します。分断中の旧leaderに書き込んだ値が成功扱いにならず、回線回復後に勝ったログへ修復される過程を追えます。実行に必要なのはPython標準ライブラリだけです。 [故障モデルと受入条件](spec.md)・[検証と測定結果](results.md)

## 実行例

リポジトリのルートから `cd 261206/raft-kv` で移動します。seed 391206で、最初のleader AへのPUTと全ノードへの適用を確認します。

```python
from raft import Cluster

cluster = Cluster(seed=391206)
cluster.run(35)
cluster.submit("A", "put-1", "put", "fruit", "apple")
cluster.run(60)

print([(event["time"], event["node"], event["request"])
       for event in cluster.trace if event["kind"] == "ack"])
print(cluster.snapshot("C")["kv"])
# [(38, 'A', 'put-1')]
# {'fruit': 'apple'}
```

`snapshot()` はローカルの適用済み状態を観測する試験用の入口です。クライアント向けの線形化可能なreadは提供しません。

## コードを読む順序

1. `Cluster.run`、 `_send`、 `_deliver` で、タイマーとRPCが仮想時刻順に進む様子を追います。 `Durable` と `Volatile` の違いは `stop` と `restart` に現れます。 [イベントと状態の実装](raft.py)
2. `_campaign` と `_vote` で、最終term、最終index、永続化した投票の順に比較します。 `_replicate` と `_append` では、直前位置を照合して競合部分だけを更新します。 [選挙と競合修復の試験](tests/test_consensus.py)
3. `_advance_commit` は現任期の一致位置を多数派で確かめます。 `_commit` は接頭辞を順に適用し、その後に応答を記録します。 `hold` がB・Cに複製されても未確定で、Bの新任期の `next` が確定すると両方が適用される例を追えます。 [旧任期の試験](tests/test_consensus.py)・[停止境界の試験](tests/test_recovery.py)・[独立トレース検査](tests/audit.py)
4. [実装演習](../../docs/katas/raft-kv/README.md)では、投票・確定・修復の判定だけを合成例で実装できます。
