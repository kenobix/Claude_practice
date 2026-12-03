# System Verification Lab 開発計画

本企画はブランチ `feat/system-verification`、worktree `~/projects/Claude_practice-261201` で進め、書き込み範囲を `261201/` に限る。MiniLMとはworktreeと固有依存を分け、共通ファイルは同時に変更しない。既存DBエンジンの変異・回帰試験は専用の試験用checkoutで行い、このworktree内の既存プロジェクトを変更しない。通常開発とレビュー済みの固定DB試験には[共通の運用手順](g1_environment_runbook.md#実運用と後続工程)を適用する。信頼できないコードを自動実行する場合は、その作業の前に必要な隔離を検証する。

単一writerのDBが成功応答を返した更新について、プロセス停止後に許される復旧結果を列挙する。第1期では選んだ入出力障害をGoで試験した。今回は有限モデルの全到達状態を調べ、反例をGoの試験入力に戻す。対象は固定版の[耐久性仕様](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/docs/durability.md)、[更新処理](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/internal/engine/disk_linux.go)、[復旧走査](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/internal/recovery/scan.go)。

## 仕様と成果物

モデルは要求、append、同期、索引公開、成功応答、停止、再起動を別アクションにする。応答済みの通番列は観測者の履歴に保存し、停止で消さない。復旧時は完全に読み取れるログのprefixを順に適用する。成功応答済みの通番までが含まれ、続く未応答の完全レコードも残り得る。後続の上書き・削除があれば古い値の存在は要求しない。破損による起動拒否は正常復旧とは別結果にする。

初期構成案はキー1個、値2種、PUT/DELETE、更新3件まで、停止1回まで。状態に上限を組み込み、設定で不都合な状態を除外しない。対象は単一writer・正常に同期するファイルシステム・プロセス障害。DB起動済みから検証し、親が成功応答を観測した列をA、最大1件の未応答更新をPとする。実ファイルの書込み前または不完全な末尾ではA、同期成功後はA+P、全バイト書込み済みで同期前ならAまたはA+Pを許容する。ライブラリ境界の試験とし、CLIの成功終了は対象外とする。電源断、媒体の虚偽応答、Go全コードの証明、分散合意は範囲外。有限状態の列挙と反例の読解にはTLA+／TLCを採用し、SMT式への翻訳や独自検査器は追加しない。[TLC](https://github.com/tlaplus/tlaplus)・[モデル例](https://github.com/tlaplus/Examples)

## 工程と試験

各行は将来の作業。前行の受入を次行の開始条件とする。各回で仕様・設定・実装のSHA、Java/JAR版、コマンド、生ログ、終了理由を docs/acceptance.md に残す。

| 工程 | ファイルと実行順 | 合格を示す観測 |
|---|---|---|
| V0 | G1受入、G2の正式保留記録、G3の合否記録後、共通準備の統合SHAと利用者の開始承認を確認して開始する。G3不合格でも開始できる。docs/mapping.md に順序・エラー・応答境界と実装箇所を対応付け、専用の試験用checkoutのkv-engineで `go test ./internal/engine ./internal/recovery` | 基準試験成功。仕様とコードの不一致は解決までV1保留 |
| V1 | spec/Durability.tla に Init、Next、型・履歴・復旧不変条件、spec/Small.cfg に有限定数と検査項目を記す。spec/ で `java -cp "$TLA_JAR" tla2sany.SANY Durability.tla` | 初期状態が成立。空DB、上書き、削除、未応答操作の残存を手で追った期待例と一致 |
| V2 | spec/ で `timeout 10m java -Xmx4g -cp "$TLA_JAR" tlc2.TLC -workers 2 -config Small.cfg Durability`。状態数、深さ、時間、deadlockを保存 | 全探索完了、予期しないdeadlock・不変条件違反0。意図した終端には終了遷移を置く。別設定で「応答後復旧には到達しない」を検査し、予想した反例で到達を示す |
| V3 | spec/Mutant.tla でappend完了前の成功応答を許す。書込み前に停止する同一プロセス障害モデルで正常版と比較。fixtures/early-ack.json に反例を保存 | 耐久性不変条件が破れ、成功通番が復旧prefixにない。構文失敗や別の違反は不合格 |
| V4 | 反例を操作列・失敗位置・許容される復旧状態に写し、試験用checkoutの internal/engine に回帰を追加。`go test -json ./internal/engine -run '^TestAckRecovery$' -count=1` と基準回帰を実行 | 既存の親子試験に合わせ、書込み前の通知で親がSIGKILLする。親が観測した応答列から復旧値と通番を照合する。正常実装は書込み前に応答せず旧prefixを復旧する。試験専用変異では、親に早期応答を観測させてから同じ書込み前の停止点で待つ。どちらも親が停止シグナルを確認し、変異だけが復旧prefixの照合に失敗する。OSキャッシュ消失を仮定しない |

V4では予定する対象パッケージと `TestAckRecovery` の一致するJSONイベントを検査する。正常版は対象テストの `run` 1件、続く `pass` 1件、終了コード0を要求する。試験専用変異は同じ対象の `run` 1件、続く `fail` 1件、終了コード非0、および応答済み通番が復旧prefixに不足したことを示す対象テストの固有診断（予定ID `ACK_PREFIX_MISSING`）を要求する。必須の子試験を使用する場合は固定IDごとに同様に照合する。パッケージの成否のみ、0件、skip、名前の不一致、ビルド失敗、タイムアウト、別のassertion失敗は判定に使えない。正常版と変異版を別checkoutで実行し、対象SHA、JSONL、stderr、終了コード、判定を一緒に保存する。[Go JSONテストイベント](https://pkg.go.dev/cmd/test2json)

反例JSONは schema_version、model_sha、db_sha、actions、expected_prefixes、actual_prefix を含む。検査器が発行した履歴を入力として、独立した期待値と実装の復旧結果を比較する。

企画の正式保留・再開は[全体計画の手順](next_project_plan.md#開発順序と開始判断)に従う。

## 予算、復旧、受入

25〜60作業時間の計画見積もり。DBの既存試験は[段階3の故障モデル](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/docs/stage3-acceptance.md)に従う。V4の対応表には、実際に再現できた履歴と抽象化に残る差を記録する。打ち切り時は未探索範囲を保存し、キー数・操作数のいずれかを減らし、対象履歴が依然到達できることを再確認する。形式検証担当とDB担当を分け、別のレビュアーが対応表、正常モデル、変異、Go試験を追試する。デモは正常探索、反例、回帰の順。次の対象はV4受入後、既存CIのlease等で有限化できる性質が見つかった場合に選ぶ。[共通予算・受入](next_project_plan.md)・[R24–R27](risk_register.md)
