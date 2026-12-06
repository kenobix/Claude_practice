# 自作SQL実行器

Python標準ライブラリで、メモリ内の表に対するSELECTの解析、計画、実行を試せます。等値INNER JOIN、WHEREの比較・AND・OR、ORDER BY、EXPLAINに対応します。 [仕様と受入条件](spec.md)・[検証と性能](results.md)・[実装演習](../../docs/katas/sql-executor/README.md)

## 実行例

リポジトリのルートから `261212/sql-executor` に移動します。CLIは合成データのpeople表とorders表を用意します。追加パッケージは不要です。

```bash
cd 261212/sql-executor
python3 -B -m mini_sql --trace
python3 -B -m mini_sql "EXPLAIN SELECT id FROM people WHERE name = 'Ada'"
```

最初のコマンドでは次のSQLを実行します。

```sql
SELECT p.name, o.item FROM people AS p
INNER JOIN orders AS o ON p.id = o.person_id
WHERE o.item <> 'pen'
ORDER BY p.name, o.item
```

```text
入力SQL
  ↓ 字句解析・構文解析
Query
  columns: p.name, o.item
  source:  people AS p
  join:    orders AS o, p.id = o.person_id
  where:   Compare(o.item, <>, 'pen')
  order:   p.name ASC, o.item ASC
  ↓ 名前解決・型検査・方式選択
Project p.name, o.item
  Sort p.name ASC, o.item ASC
    Filter WHERE
      NestedLoopJoin ON p.id = o.person_id
        TableScan people AS p (4 rows)
        TableScan orders AS o (7 rows)
  ↓ 実行は葉の行から根へ
[('Ada', 'book'), ('Ada', 'book'), ('Lin', 'lamp')]
```

入力行数の積は28なのでNested Loop Joinを選びます。Adaの注文には同じbookが2行あり、両方を返します。ペンはWHEREで落ち、注文品がNULLなら比較結果がUNKNOWNになるため通過しません。人のIDと注文側のIDが両方NULLでも結合しません。2番目のコマンドでは `IndexLookup people.name` が表示されます。EXPLAINは行を走査しません。

## 自分の表で使う

```python
from mini_sql import Database

db = Database()
db.add_table("items", [("id", int), ("tag", str)],
             [(1, "red"), (2, "red"), (3, None)])
db.create_index("items", "tag")
sql = "SELECT id FROM items WHERE tag = 'red' ORDER BY id DESC"
assert db.run(sql) == [(2,), (1,)]
print(db.run("EXPLAIN " + sql))
```

`access="scan"` で全件走査、`join="nested"` または `join="hash"` で結合方式を指定できます。`prepare(sql)` は再利用できる計画を返し、その `execute()` と `explain()` で処理と表示を分けられます。登録データは固定したタプルに保存します。型は64ビット整数、Unicode文字列、NULLで、未対応の構文・型や曖昧な列は `SQLError` として返します。

## コードを読む順序

1. [字句とAST](mini_sql/syntax.py) の `tokenize`、`Parser.query`、`condition` で、SQLが名前と演算の形に分かれる箇所を追います。
2. [名前解決と計画](mini_sql/engine.py) の `resolve`、`bind`、`Database.plan` で、列名をタプルの位置に変換し、計画を組み立てます。
3. 同じファイルの `run`、`nested_loop_join`、`hash_join` を比べます。索引の場合は `create_index` と `choose_access` から候補行の取得に進み、WHERE全体の評価を確認します。
4. [SQLiteとの差分試験](tests/test_differential.py) と [計測](benchmark.py) で、順序、重複、計時範囲を確認できます。
