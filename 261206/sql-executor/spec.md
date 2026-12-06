# 自作SQL実行器の仕様と受入条件（S0）

## SQLとデータ

```ebnf
query      = ["EXPLAIN"] "SELECT" ("*" | column {"," column})
             "FROM" source ["INNER" "JOIN" source "ON" column "=" column]
             ["WHERE" disjunction]
             ["ORDER" "BY" order_item {"," order_item}] [";"] EOF
source     = name ["AS" name]
column     = [name "."] name
order_item = column ["ASC" | "DESC"]
disjunction = conjunction {"OR" conjunction}
conjunction = condition {"AND" condition}
condition  = "(" disjunction ")" | operand comparator operand
             | operand "IS" ["NOT"] "NULL"
operand    = column | integer | string | "NULL"
comparator = "=" | "!=" | "<>" | "<" | "<=" | ">" | ">="
```

識別子はASCIIの英字またはアンダースコアで始まり、続く文字にASCIIの数字も使えます。識別子とキーワードの大小文字は区別しません。文法に現れるキーワードは識別子に使えません。文字列を単一引用符で囲み、内部の単一引用符は二重にします。整数は10進の符号付き64ビットです。SQLは1文で、16,384文字・1,024トークン（EOFを除く）・条件の括弧32階層を上限とします。

- Python APIで名前、列型、行を登録します。列は1個以上で名前は一意です。型は `int`（符号付き64ビット）、`str`（NULを含まないUTF-8表現可能なUnicode）、全列で `None` を使えます。真偽値、浮動小数点、バイト列、暗黙の型変換は拒否します。表の再登録、列数の不一致、型の不一致も拒否します。
- 結合は最大1個で、ONの左右はそれぞれ別の入力表に属する同じ型の列です。同じ表の結合では別名を使います。曖昧または未知の列、重複する表別名、異なる型の比較を実行前に拒否します。列とNULLの比較は許可します。`*` はFROM、JOINの順に全列を展開します。
- 比較にNULLが含まれるとUNKNOWN。AND・ORはSQLの三値論理で評価し、WHEREはTRUEの行だけ通します。結合キーのNULL同士も一致しません。`IS NULL` と `IS NOT NULL` は真偽のいずれかを返します。
- 入力、射影、結合の重複を保持します。等しいキーが左右にm件とn件あればm×n件を出力します。ORDER BYの名前は入力列を指し、左から比較します。ASCはNULLが先で、DESCはNULLが後です。整数は数値順、文字列はUnicodeコードポイント順です。同順位内とORDER BYなしの場合の順序は未規定です。
- 集約、DISTINCT、サブクエリ、外部結合、3表以上の結合、列の別名、式による射影、ORDER BYの列番号、コメント、引用符付き識別子、書込みSQLは受け付けません。データはメモリ内で登録時に固定します。並行操作、永続化、B+Tree、MVCC、分散SQLは対象外です。

## 計画と実行

解析 → AST → 名前解決と型検査 → 物理計画 → 実行。物理計画は `Project` を根とし、必要なら `Sort`、`Filter`、`NestedLoopJoin` または `HashJoin` を配置し、葉に `TableScan` または `IndexLookup` を置きます。EXPLAINは計画を表示します。

- Hash Joinは右の非NULLキーごとに行のリストを作り、左を走査して一致行を列挙します。自動選択は入力行数の積が64以下ならNested Loop、65以上ならHash。入力の左右は入れ替えません。試験・計測では結合方式を強制できます。
- ハッシュ索引は表の列単位で明示的に作成します。NULLは登録せず、重複をバケット内に保持します。単一表のWHEREをANDで分解し、索引がある列と非NULLリテラルとの等値を先頭から1個採用します。ORの内側には部分検索を適用せず、結合の入力には索引を適用しません。候補行にWHERE全体を再適用します。索引を無効にして走査を強制できます。
- 統計は入力行数だけを使用します。索引選択に選択率、結合選択にキー分布や結果件数を使いません。最適性は保証しません。

## 固定する試験と計測

| 工程 | 合格条件 |
| --- | --- |
| S1 | 字句・ASTと手計算を照合。AND優先、括弧、NULL、ソート、重複、登録エラー、文法と入力の上限を確認。 |
| S2 | 両方向の列指定、空の左右、重複、偏り、未一致、NULL、自己結合を両方式・SQLiteと照合。固定値は左 `(1,'A'),(1,'A'),(2,'B'),(NULL,'N')`、右 `(1,'x'),(1,'y'),(3,'z'),(NULL,'n')` で `('A','x')` と `('A','y')` が各2件。 |
| S3 | 等値と残余条件、OR回避、NULL、空の結果、重複、境界64/65とEXPLAINの演算子を確認。 |
| S4 | Python標準 `sqlite3` のメモリDBで対応SQLを独立照合。固定試験とseed 0〜39で生成する小規模データを使用。順序指定なしはCounterで多重集合比較。順序指定ありは全順位が決まる入力、または同順位の多重集合で比較。結合結果欠落、重複消失、WHERE、誤索引の4変異で対応試験が失敗。独立レビュー、限定再レビュー、教材採点器、CI、Pages確認を実施。 |

性能はseed 20261206の合成データで、各設定2回のウォームアップ後に15回測ります。走査・索引比較は1,000件と10,000件で、等値の選択率を1%、50%とします。結合は80×80と300×300件で、均等と約80%の集中キーを比較します。データ生成と登録、索引構築、SQL解析、計画作成、全結果の実行、SQLiteとの照合を別々に測り、中央値・nearest-rank p95、出力件数、設定ごとのプロセス最大RSSを記録します。LinuxのCPU 1スレッド、全測定最大120秒、プロセスの上限2 GiB、開始時の利用可能メモリ3 GiB以上。速度差は記録・解釈する項目で、合否は結果の一致と資源上限で判定します。

モデルの分割は[自作言語とVM](../../261126/README.md)、索引なしとの対照は[Search Engine](../../261209/README.md)、索引と原データの責務の分離は[Database Engine](../../261118/README.md)を参照します。SQLite照合は型をそろえた本仕様の部分集合を対象とします。 [SQLite SELECT](https://sqlite.org/lang_select.html)・[SQLiteの式](https://sqlite.org/lang_expr.html)

## 作業と統合

2026-12-06の依頼に基づく初回枠は2時間、追加費用0円、CPUのみ。既存Python標準ライブラリを使い、入力は合成データに限ります。専用worktreeと `feat/261206-sql-executor` でS0〜S4を進め、公開対象は実行器・試験・性能記録・教材・関連する共通知見と索引ページです。必須試験や独立レビューに失敗したら修正し、影響範囲を再検証します。時間・利用枠が不足した場合はSHA・証跡・再開手順を保存します。最終差分はDraft PRで公開し、[自動受入条件](../../docs/engineering/development-workflow.md#条件付きの自動受入)を満たす同一HEADをsquash方式でmainに統合します。
