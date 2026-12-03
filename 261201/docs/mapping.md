# 固定DBの仕様と実装の対応

対象は `e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa` の `261118/kv-engine`。[耐久性仕様][durability]、[更新の実装][disk]、[Openとロックの実装][open]、[復旧走査][scan]、[段階3の故障モデル][stage3]を同じSHAで照合した。

| 境界 | 固定DBの実装 | 試験とモデルでの扱い |
| --- | --- | --- |
| 起動済みの単一writer | `lockDirectory` が `flock(LOCK_EX|LOCK_NB)` を取得し、`DB.update` はmutexを保持する。 | DBのOpen成功後から始め、1件ずつ要求する。Open時の名前の永続化とロック取得は前提。 |
| 要求と通番 | `DB.update` は `ready`、入力、通番と容量の上限を確認してから `LatestSequence+1` でレコードを作る。存在しないキーのDELETEにも通番を割り当てる。 | 有効な1キーのPUT・DELETEを扱う。通番の欠番と重複を許さない。 |
| append | `writeAllAt` が末尾の `WriteAt` を繰り返し、短い成功書込みを補完する。0バイトや不正な長さは `io.ErrShortWrite`。一部を書いた後のエラーも失敗。 | 書込み前、不完全な末尾、完全なレコードを区別する。プロセス停止の正例は `TestCrashRecoveryCheckpoints`。 |
| 同期と索引公開 | append成功後に `file.Sync`。書込み・同期に失敗した場合は `db.failed` を設定して通番0とエラーを返す。同期成功後に索引と `LatestSequence` を更新する。 | `TestSyncOrdering` と `TestDiskWriteAndSyncFailures`。モデルは同期と索引公開を別遷移にする。 |
| 成功応答 | 索引公開後に `DB.update` が `seq, nil` を返す。既存の親子試験では子が成功戻り値から応答を送り、親が受け取った通番を履歴に追加する。 | プロセス停止後も親の履歴を保持する。CLIのClose、stdoutとexit 0は別の観測境界で、この企画の範囲外。 |
| I/Oエラーの後 | 更新のwrite/SyncエラーやGetのread/CRCエラーで失敗状態に入る。操作は `Close` を除き `ErrRecoveryRequired`。入力・上限エラーでは失敗状態に入らない。 | 同期失敗後にも完全レコードが残ることがある。形式モデルの通常探索は同期が正常に動作する場合に限り、I/O注入の回帰は固定DBの基準試験が扱う。 |
| 正常EOF | `recovery.Scan` はファイルヘッダーを検証し、通番・長さ・CRCを検査しながらPUTで索引に追加、DELETEで取り除く。 | `TestScanBoundaries`。復旧prefixの順に適用し、最終値または不存在と最新通番を照合する。 |
| 不完全な末尾 | `Scan` は観測サイズの終端に達した不完全レコードを `ErrIncomplete` とする。`openDisk` は診断を全量出力し、`Truncate(ValidBytes)`、Syncの順に成功した場合にDBを返す。 | `TestTailRecoveryConditions`、`TestRecoveryDiagnosticCompletion`。正常復旧の結果は最後の完全レコードまで。診断や修復のI/O失敗は基準試験の範囲。 |
| 起動拒否 | 破損、未知の形式、観測した終端より前の読み取り途絶では起動を拒否する。完全レコードのCRC不一致や短いファイルヘッダーも修復しない。 | `TestCorruptionNeverTruncates`、`TestScanReadErrors`、`TestScanHeaderEarlyEOF`。モデルでは破損による起動拒否を別の結果にする。 |

耐久性仕様のOpen手順は、既存DBの復旧検証とディレクトリ・実親の同期を更新許可の前提としている。固定実装ではディレクトリ・実親を同期してから `Scan` する。初回のOpenはモデルの開始前に完了している。停止後の再Openは、ファイル操作を抽象化し、正常復旧と破損による起動拒否を区別する。更新と応答の順序に食い違いは見つからなかった。

## 停止位置と正常復旧の期待値

親が受け取った成功応答の操作列を `A`、最大1件の未応答操作を `P` とする。既存の親子試験は通知を受けた親がSIGKILLし、子の終了シグナルを待ってから再Openする。OSとページキャッシュは生存する。

| 停止位置 | 許容する復旧prefix | 根拠 |
| --- | --- | --- |
| `before_write`、`partial_header`、`partial_body` | `A` | 完全な後続レコードがない。 |
| `after_write`、`before_sync` | `A` または `A + P` | 未同期の完全レコードが読めることがある。段階3のSIGKILL試験で観測したのは `A + P`。 |
| `after_sync`、`before_ack` | `A + P` | Sync成功後。親がまだ応答を受け取っていない場合もレコードを含む。 |
| `after_ack` | `A` | 今回の操作はすでに `A` に含まれる。 |

最新通番と対象キーの値をともに見る。上書きや削除が続いた場合は、復旧後に古い値を検索できることを条件にしない。実機電源断、媒体の虚偽応答、複数writer、Go実装全体の証明は計画の対象外。

## V4で再現した反例

| モデルの操作・観測 | 固定DBの回帰試験 |
| --- | --- |
| `Request(PUT(k, v1))`、通番1 | 空のDBを用意し、既存の子プロセスへfixtureの更新を送った。 |
| 変異の `EarlyAcknowledge` | 試験専用の子が、実際の `WriteAt` の直前にレコードの通番1を親へ送った。正常版の親はこの応答を受け取らなかった。 |
| `StopAt`、書込み前 | 両版で同じ `before_write` の通知を受け、親がSIGKILLして終了シグナルを確認した。 |
| `Restart`、正常復旧 | 両版とも再Open後はヘッダーだけのログ、通番0、キーなし。正常版は空の応答列と一致した。変異版だけが親の観測列 `[1]` を満たさなかった。 |

変異は試験用の応答経路に入れた。固定DBの製品コードと停止点は両版で共通。V4が実プロセスで再現した履歴は、空DBへの1件のPUTを実際の書込み前で止めるもの。未同期の完全レコードが消失し得るというモデルの分岐は、このGo回帰では再現していない。OSのキャッシュ消失を仮定せず、固定DBの復旧結果を確認した。[V4受入記録](acceptance.md#v4-固定dbの正常版と変異版)

[durability]: https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/docs/durability.md
[disk]: https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/internal/engine/disk_linux.go#L227-L302
[open]: https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/internal/engine/disk_linux.go#L94-L224
[scan]: https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/internal/recovery/scan.go#L66-L121
[stage3]: https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/docs/stage3-acceptance.md
