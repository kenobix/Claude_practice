# 分散KV・Raftシミュレーター

[初学者向け用語集](glossary.md)

固定3ノードで、選挙、ログ複製、PUT・DELETEを仮想時刻のイベントとして処理します。分断された旧leaderが新規操作の成功を返せないことと、通信が戻ると多数派で確定したログに収束する過程を追えます。 [故障モデルと受入条件](spec.md)・[試験・性能と再現手順](results.md)・[実装演習](../../docs/katas/raft-kv/README.md)

## 実行例

リポジトリのルートからBashで実行します。Python 3.12の標準ライブラリで、最初のleader AへのPUTとCへの適用を確認します。

```bash
cd 261211/raft-kv
python3 -B - <<'PY'
from raft import Cluster

cluster = Cluster(seed=391206)
cluster.run(35)
cluster.submit("A", "put-1", "put", "fruit", "apple")
cluster.run(60)

print([(event["time"], event["node"], event["request"])
       for event in cluster.trace if event["kind"] == "ack"])
print(cluster.snapshot("C")["kv"])
PY
```

```text
[(38, 'A', 'put-1')]
{'fruit': 'apple'}
```

`snapshot()` は指定ノードが適用したローカル状態を試験用に返します。クライアント向けの線形化可能なreadは提供しません。

## 分断からの回復

同じディレクトリで[固定シナリオ](tests/scenarios.py)を実行し、成功応答と各ノードの最終状態を表示できます。

```bash
python3 -B - <<'PY'
from tests.scenarios import of_kind, partitioned

cluster = partitioned()
print([(entry["time"], entry["node"], entry["request"])
       for entry in of_kind(cluster, "ack")])
print({node: cluster.snapshot(node)["kv"] for node in ("A", "B", "C")})
PY
```

```text
[(38, 'A', 'base'), (125, 'B', 'new'), (144, 'B', 'delete')]
{'A': {'new': 'v2'}, 'B': {'new': 'v2'}, 'C': {'new': 'v2'}}
```

tick 50でAを分断し、Aに `lost` を送ります。成功の記録は `base`、`new`、`delete` の3件です。tick 160で通信を戻した後、Aの未確定ログは置き換わり、3台の状態がそろいます。

## コードを読む順序

1. `Cluster.run`、 `_send`、 `_deliver` で、タイマーとRPCが仮想時刻順に進む様子を追います。 `Durable` と `Volatile` の違いは `stop` と `restart` に現れます。 [イベントと状態の実装](raft.py)
2. `_campaign` と `_vote` では、現在のtermで投票可能か、候補のログが同等以上に新しいかを確認します。ログの最終termが等しいときは最終indexを比べます。 `_replicate` と `_append` では、直前位置を照合して競合部分だけを更新します。 [選挙と競合修復の試験](tests/test_consensus.py)
3. `_advance_commit` は現任期の一致位置を多数派で確かめます。 `_commit` は接頭辞を順に適用し、その後に応答を記録します。 `hold` がB・Cに複製されても未確定で、Bの新任期の `next` が確定すると両方が適用される例を追えます。 [旧任期の試験](tests/test_consensus.py)・[停止境界の試験](tests/test_recovery.py)・[独立トレース検査](tests/audit.py)

ストアと配送はメモリ上で模擬します。実際のディスクやネットワークの保証は対象外です。 [TLCの検証範囲](results.md#tlcでの限定検証)・[品質監査](../../docs/phase4-quality-audit.md#raft)
