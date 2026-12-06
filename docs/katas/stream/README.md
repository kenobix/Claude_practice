# 窓とwatermark

前提は半開区間とPythonの辞書です。`run(records, width, lateness, max_windows, max_ids)` を実装します。入力は検査済みのイベント・watermark辞書で、時刻は非負の整数です。行と診断件数を返します。既定の幅10、遅延2では、時刻9のイベントは `[0,10)` に入り、watermark 11では未確定、12で確定します。

幅 `width` は正の整数、許容遅延 `lateness` と容量 `max_windows`・`max_ids` は非負の整数とします。容量は開いている窓とキーの組数、および保持中のイベントID数を表します。

```python
rows, stats = run([
    {"kind": "event", "event_id": "a", "key": "x", "event_time": 9, "value": 5},
    {"kind": "event", "event_id": "b", "key": "x", "event_time": 2, "value": 7},
    {"kind": "event", "event_id": "a", "key": "x", "event_time": 9, "value": 5},
    {"kind": "watermark", "time": 12},
])
# rows == [{"window_start": 0, "window_end": 10, "key": "x", "count": 2, "sum": 12}]
# stats["accepted"] == 2、stats["duplicate"] == 1、stats["watermark"] == 1
```

診断には `COUNTERS` の全項目を含めます。入力は検査済みなので `invalid` は0です。

- ヒント1。窓の終端とキーを組にして状態を持ちます。watermarkが逆行した場合は、状態を保って診断だけを増やします。
- ヒント2。確定済みの窓への入力を先に遅延扱いにし、次に同一IDの再送・内容違い、最後に容量超過を判定します。
- ヒント3。確定した窓のIDも解放します。同じwatermarkで複数の窓を確定するときは、終端・キーの順に出力します。EOFで残りを確定します。

採点は固定の例、容量、確定したIDの解放を既存の独立参照と照合します。遅延判定から境界の等号を外した変異を検出します。解答では窓とID表を一緒に更新します。 [解答](solution.py)・[製品エンジン](../../../261208/stream_engine/engine.py)・[合成例と独立参照](../../../261208/tests/oracle.py)・[採点](test_kata.py)
