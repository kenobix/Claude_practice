# ストリーム集計器の用語集

[イベント時刻・窓・ウォーターマークの共通定義](../docs/engineering/glossary.md#distributed)も参照してください。ここでの集計と重複判定は1プロセス内の契約です。

| 用語 | ストリーム集計器での意味 |
| --- | --- |
| 固定長の半開区間（half-open tumbling window） | 開始を含み終わりを含まない、重ならない窓です。`[0, 10)` に時刻9は含まれ、時刻10は次の窓に入ります。[集計実装](stream_engine/engine.py) |
| 許容遅延（allowed lateness）と `late` | 許容遅延を `L` とし、`窓の終端 + L <= watermark` で確定します。確定済み窓への入力は `late` と数えます。その窓の出力は再発行しません。[境界の試験](tests/test_stream.py) |
| `duplicate` と `conflict` | 開いている窓に保持したIDに対し、同じ内容なら重複、異なる内容なら衝突です。窓を確定するとIDは解放されます。以後の古い窓への入力は、重複判定の前に `late` として扱います。[入力の判定順](README.md) |
| JSON LinesとEOF（End of File） | JSON Linesは1行を一つのデータとして読む形式です。このCLIではイベント行とウォーターマーク行を受け取ります。入力の終端では残っている非空の窓を確定します。[入出力の仕様](README.md) |
