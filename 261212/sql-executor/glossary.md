# 自作SQL実行器の用語集

[SQL・索引・実行計画の共通定義](../../docs/engineering/glossary.md#database)、[構文解析とAST](../../docs/engineering/glossary.md#runtime)も参照してください。この実行器はメモリに登録した表に対するSELECTの部分集合を扱います。

| 用語 | かんたんな説明と、この実行器での意味 |
| --- | --- |
| 射影（projection）と選択（selection） | 射影は表示する列を選び、選択は条件に合う行を選びます。この実行器では `Project` と `Filter` がそれぞれを担当します。[実装](mini_sql/engine.py) |
| 三値論理（three-valued logic）と `NULL` | 値の欠如を表す `NULL` を比較に使うと `UNKNOWN` になります。`WHERE` はTRUEだけを通すので、NULLを調べたいときは `IS NULL` を使います。結合でもNULL同士は一致しません。[比較の仕様](spec.md)・[基礎試験](tests/test_basic.py) |
| 内部等値結合と多重集合（inner equi-join / multiset） | 左右で等しい非NULLキーを持つ行の組を返す結合です。重複を保持するので、同じキーが左2件、右3件なら6件を返します。多重集合は同じ結果行が何件あるかも区別します。[結合試験](tests/test_join.py) |
| Nested Loop JoinとHash Join | Nested Loopは左右の行の組を比較します。Hash Joinは右の非NULLキーごとに行をまとめ、左のキーで引きます。自動選択は入力行数の積が64以下なら前者、65以上なら後者です。[計画と実行](spec.md) |
| `EXPLAIN`、索引検索、残りの条件 | `EXPLAIN` は実行計画を表示します。この実装のハッシュ索引は単一表の条件から等値条件を選んで候補を絞り、候補にも `WHERE` 全体を再適用します。[索引の試験](tests/test_index.py) |
| 独立照合と同順位 | SQLiteで同じ範囲のSQLを実行して結果を照合します。`ORDER BY` が指定されていないときや、指定された列では順位が決まらない行の比較では、出現件数も含めて照合します。[差分試験](tests/test_differential.py) |
