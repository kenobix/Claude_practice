# 受入記録

## 対象と進捗

- 開発基準 `289ec6fe38116d33b6757720fc1d7455aeb6dda5`、ブランチ `feat/system-verification`。
- 固定DB `e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa`。
- G0・G1・G3は正式受入済み。G2は正式保留。2026-12-03 JSTに利用者のV0着手承認を確認した。
- V0〜V4の必須技術試験はすべて合格。実装・技術検証の進捗は5/5工程（100%）。
- 企画の正式受入は、統合担当が固定した対象コミットでの独立最終レビューと利用者の承認を待つ。

## V0 仕様との対応と基準回帰

| 試験ID | 期待値 | 結果 |
| --- | --- | --- |
| V0-BOUNDARY | 実worktreeと専用一時領域で模擬書込みに成功し、範囲外の模擬書込みを拒否する。 | 合格。許可先2件成功、範囲外は `EROFS (30)`。試験後に模擬ファイルがないことを確認した。[原ログ](../evidence/v0/boundary.log) |
| V0-ENV | G1の固定版を読み取り専用で再利用し、専用checkoutとキャッシュで実行する。 | 合格。Temurin 21.0.13.1+2、TLA+ Tools配布タグ `v1.8.0`（JAR内部表示 `2.0 2026-11-28`）、Go 1.27.4 linux/amd64、`GOTOOLCHAIN=local`、ext4。[原ログ](../evidence/v0/environment.log) |
| V0-MAP | 順序、成功応答、失敗と復旧の分岐を固定版の仕様と実装に対応付ける。 | 技術合格。[対応表](mapping.md)に記録した。 |
| V0-BASELINE | 専用checkoutの `261118/kv-engine` で `go test ./internal/engine ./internal/recovery` が成功する。 | 合格。engine 4.538秒、recovery 0.002秒、終了コード0、stderrなし、壁時計7.79秒。両パッケージの処理を完了した。[標準出力](../evidence/v0/v0-baseline.stdout) |
| V0-IDS | JSONイベントで対応表の主要試験IDが実行され、合格したことを確認する。 | 合格。下記9件は各 `run` と `pass` が1件、fail・skipは0件。 |

V0-ENVの下準備で未導入の `unzip` を呼び出して終了コード127で停止した。追加導入をせず、Python標準ライブラリでマニフェストを読み取った後、基準回帰を実行した。DBの固定SHAとcheckoutの差分なしを試験前後に確認した。

V0-IDSはREADMEの再現スクリプトが作成した別の固定checkoutで `go test -json ./internal/engine ./internal/recovery` を実行した。engineはpassイベント269件、recoveryは3件。親テストとサブテストを含み、fail・skipは0件。終了コード0、stderrなし。

- engineの確認IDは `TestCrashRecoveryCheckpoints`、`TestSyncOrdering`、`TestDiskWriteAndSyncFailures`、`TestTailRecoveryConditions`、`TestRecoveryDiagnosticCompletion`、`TestCorruptionNeverTruncates`。
- recoveryの確認IDは `TestScanBoundaries`、`TestScanReadErrors`、`TestScanHeaderEarlyEOF`。
- V0-IDSのJSONLは可逆圧縮し、stderr、終了コード、展開後の原ログを照合するSHA-256とともに [evidence/v0/ids](../evidence/v0/ids/) に保存した。基準回帰の原ログは [evidence/v0](../evidence/v0/) に置いた。

独立担当が対応表と原ログを照合した。初回Openと再Openの説明および実装リンクに関するLow 1件を修正し、再照合後の残存指摘は0件。照合対象は基準HEADと対応表のSHA-256 `1a99d29be36de13608408e8b56d0352abdc0b369d496238b74c1064ac6e0de04`。作業前後の対象ブランチ、main、origin/mainのローカル参照を照合した。V0の計測区間は11:31〜11:37 JSTの約6分。

### V0の再開確認

2026-12-03 JST。作業開始時の既存成果物を保全し、V0だけを確認した。G1の安全性検証は再実施せず、標準サンドボックス、既定の書込み範囲、固定ツールを引き継いだ。

| 試験ID | 今回の結果 |
| --- | --- |
| V0-MAP | 合格。対応表のSHA-256が独立照合済みの値と一致した。実装の追記、同期、索引公開、成功応答の順序と、正常EOF、不完全末尾、破損時の起動拒否を照合した。 |
| V0-BASELINE-RECHECK | 合格。固定DBの新しい専用checkoutで `go test ./internal/engine ./internal/recovery` を実行。engine 4.654秒、recovery 0.002秒、終了コード0、stderrなし。壁時計7.77秒。試験前後のcheckoutに差分なし。[原ログ](../evidence/v0/recheck/) |

V0の必須条件は仕様と実装の対応および基準回帰の成功。2件とも合格し、V0は受入可と判定した。V0に未完了の必須項目はない。保証範囲は正常な同期を前提にした単一writerのプロセス障害で、実機電源断は範囲外。共有Git参照と共通ファイル（R02・R37）は統合担当が管理する。今回の作業は約2分、追加支出は0円。後続工程の再開は利用者の指示を待つ。

## V1 モデルと期待例

初回作業枠は1時間。V0の技術合格と独立照合後に開始した。

| 試験ID | 期待値 | 結果 |
| --- | --- | --- |
| V1-SANY | `spec/` の作業コピーで `java -cp "$TLA_JAR" tla2sany.SANY Durability.tla` が構文と意味を検査できる。 | 合格。終了コード0、stderrなし。[原ログ](../evidence/v1/v1-sany.stdout) |
| V1-EXAMPLES | 明示した初期状態が成立し、手計算の通番列、値、復旧結果に9件とも一致する。 | 合格。9初期状態、96生成・87相異・残キュー0、深さ13、終了コード0、stderrなし。壁時計0.47秒。[原ログ](../evidence/v1/v1-examples.stdout) |

[Small.cfg](../spec/Small.cfg)に有限定数と検査項目を定義した。[Examples.tla](../spec/Examples.tla)に、空DB、上書き、削除、書込み前、不完全末尾、未同期完全レコードの消失と残存、同期済み未応答、破損による起動拒否を固定した。各例で開始状態と、終点の親の応答列・復旧通番列・値・終了状態を検査する。

最初の例検査はTLA+のstutteringで途中に留まり続ける反例を返した（終了コード13）。有限の手順を再生する例用仕様に弱公平性を加え、全9件の終点への到達を確認した。通常モデルの `Next` は変えていない。初回原ログは専用一時領域の `v1-examples-initial.stdout`。再試験は `timeout 10m java -Xmx4g -XX:-UsePerfData -Djava.io.tmpdir="$TMPDIR" -cp "$TLA_JAR" tlc2.TLC -workers 2 -noGenerateSpecTE -metadir "$LAB_TMP/v1-meta-final" -config Examples.cfg Examples`。固定ツールはV0-ENVと同じ。

独立照合時の4入力と保存ログを再照合した。入力のSHA-256は [spec-inputs.sha256](../evidence/v1/spec-inputs.sha256) に記録した。残存リスクはR24の抽象化、R25の探索範囲、R26の到達性。追加支出は0円。

## V2 全探索と到達性

初回作業枠は1時間。V1の独立レビュー後に開始した。固定ツールはV0-ENVと同じ。試験のコマンド、入力のSHA-256、原ログ、メモリ、時間、終了コードは各証跡ディレクトリに保存した。

| 試験ID | 期待値 | 結果 |
| --- | --- | --- |
| V2-SMALL | `Durability` を `Small.cfg` で全探索し、型・履歴・耐久性・復旧の違反と予期しないdeadlockが0件。 | 合格。1初期状態、1,544生成・1,047相異・残キュー0、深さ19。終了コード0、壁時計0.52秒。[証跡](../evidence/v2-small/) |
| V2-REACH | 同じモデルで `NoAckRecovery` を加えると違反し、成功応答後の正常復旧に到達する。 | 合格。終了コード12、違反は `NoAckRecovery`。8状態の反例で親の成功通番 `[1]` と復旧通番 `[1]` が一致。壁時計0.47秒。[証跡](../evidence/v2-reachability/) |

V2-SMALLは状態制約を使わず、終了遷移と終端の自己ループを定義した。deadlock検査を有効にしたまま探索を完了した。V2-REACHは目的の到達を示した時点で停止し、全探索はV2-SMALLの結果で判定する。反例の順序は要求、append、同期、索引公開、成功応答、停止、再起動。

両方とも4 GiBヒープ、2 workers、10分制限内。試験前後でSwapFreeは変化しなかった。残存リスクはR25の有限範囲とR26の変異による確認。次は書込み前に早期応答する変異を検査する。追加支出は0円。

## V3 早期応答の反例

初回作業枠は1時間。V2の技術合格と独立照合後に開始した。

| 試験ID | 期待値 | 結果 |
| --- | --- | --- |
| V3-MUTANT | 同一の書込み前停止で早期応答を許すと、正常復旧で応答済み通番が欠ける。 | 合格。終了コード12。違反は `AckPrefix` のみ。初期状態から要求、早期応答、書込み前停止、再起動の5状態。応答列 `[1]`、復旧列 `[]`、壁時計0.54秒。[証跡](../evidence/v3/) |
| V3-FIXTURE | TLCの反例を、操作・停止点・期待prefix・実際のprefixに対応付ける。 | 合格。`PUT(k, v1)`、通番1、`before_write`、期待 `[[1]]`、実際 `[]`。[反例fixture](../fixtures/early-ack.json) |

変異で加えた遷移は `EarlyAcknowledge` のみ。停止と正常復旧はV2のモデルと同じ。正常モデルのV1-EXAMPLESでは書込み前停止で未応答の通番は復旧されず、V2-SMALLで応答済み通番が保持された。V3の `model_sha` は3入力のファイル名と各SHA-256を並べたJSONのSHA-256で、未コミットのモデルを識別する。TLCの版、コマンド、入力、原ログ、JSON、終了コード、試験時間は証跡に保存した。

TLCは4 GiBヒープ、2 workers、10分制限内。残存リスクはR26のモデル反例と実行試験の対応、R27の適用範囲。次は固定DB上で反例を再現し、正常版と試験専用変異版の結果を照合する。追加支出は0円。

## V4 固定DBの正常版と変異版

2026-12-03 12:08 JSTに再開。V1〜V3の独立照合結果、原ログの終了理由、実行入力のSHA-256、V3の反例fixtureを照合した。V1のSANYと9例、V2の全探索と到達性、V3の指定不変条件の反例で必要な証跡がそろっていた。V4の作業枠は1時間とし、固定環境で開始した。G0〜G3とV0〜V3の試験は再実行していない。

| 試験ID | 期待値 | 結果 |
| --- | --- | --- |
| V4-NORMAL | 正常版の `TestAckRecovery` が `run` 1件、`pass` 1件、終了コード0。 | 合格。書込み前に応答なし。親がSIGKILLを確認し、通番0・キーなしに復旧。標準エラーは空。実時間3.14秒。[証跡](../evidence/v4/normal/) |
| V4-MUTANT | 変異版の同じテストが `run` 1件、`fail` 1件、非0終了。診断は `ACK_PREFIX_MISSING`。 | 合格。親は通番1の早期応答を受けた。同じ書込み前の停止点でSIGKILLを確認し、通番0・キーなしに復旧した。終了コード1、標準エラーは空。実時間0.47秒。[証跡](../evidence/v4/mutant/) |
| V4-BASELINE | 基準回帰が両checkoutのengineとrecoveryで成功する。 | 合格。正常版は `go test ./internal/engine ./internal/recovery` で実時間4.66秒。変異版は予定どおり失敗する対象テストを `-skip '^TestAckRecovery$'` で除き、実時間4.78秒。両方とも終了コード0。[正常版の標準出力](../evidence/v4/normal/baseline.stdout)・[変異版の標準出力](../evidence/v4/mutant/baseline.stdout) |
| V4-JUDGE | 対象イベントの不足、skip、別のテストまたはパッケージ、別の失敗やタイムアウトを合格にしない。 | 合格。実測のJSONLから作った判定用の異常入力10件をすべて拒否した。[判定ログ](../evidence/v4/validator-controls.log) |

対象はSHA `e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa`、Go 1.27.4、`GOTOOLCHAIN=local`、Linux/amd64、ext4。両版は同じ [反例fixture](../fixtures/early-ack.json) と [親の試験](../regression/ack_recovery_linux_test.go) を使った。変異版は子の `WriteAt` ラッパーだけに呼び出しを追加し、書込み前の通知より先に通番1の応答を送った。親は既存ヘルパーで実際のSIGKILL終了を確認した。製品コードは両checkoutで同じSHAのまま。V4の詳細は [対応表](mapping.md#v4で再現した反例) に記録した。

### 残存リスクと正式受入

- **R24・R25**。モデルはキー1個、値2種、更新最大3件、停止1回。固定DBでは選んだ停止点を試験した。実機電源断、媒体の虚偽応答、複数writer、Go実装全体の正しさは検証範囲外。
- **R26・R27**。応答後の正常復旧と早期応答の反例は観測済み。V4が再現したのは空DBへの1件のPUTを実際の書込み前で止める履歴。形式モデルに含まれる未同期の完全レコードの消失は、この回帰で扱っていない。
- **V4の予備レビュー Low 1件**。判定スクリプトは指定の診断を含む変異版の記録に、パッケージ単位や標準エラー出力の無関係なpanicが混ざっても受理する場合がある。保存済みの実行ログには該当する出力がなかった。独立最終レビューではこの判定の限界と、対象テスト外の異常がないことを原ログで確認する。
- **R07・R35**。レビュー対象を基準HEADと [ファイル別SHA-256](../evidence/review.SHA256SUMS) で識別する。統合担当がコミットを作った後、レビュー対象の完全SHAで証跡との一致を確かめる。
- **R02・R37・R38**。共有参照とルートREADMEの統合を統合担当へ引き継ぐ。今回のGo試験は順に実行し、TLCによる追加探索は行っていない。

V0〜V4は技術条件を満たし、受入可能と判定した。企画の正式受入は対象コミットでの独立最終レビューと利用者の承認後に記録する。追加支出は0円。

### 独立レビューへの引継ぎ

1. 開発基準 `289ec6fe38116d33b6757720fc1d7455aeb6dda5`、固定DB SHA、レビュー対象コミットを記録する。レビュー対象からリポジトリのルートで `sha256sum -c 261201/evidence/review.SHA256SUMS` を実行し、今回の技術証跡と照合する。
2. [固定DBとの対応](mapping.md) と [モデル・設定](../spec/) を計画と突き合わせる。V1の手計算の期待例、V2の全探索と応答後の正常復旧、V3の `AckPrefix` の反例がそれぞれ成立したことを確認する。
3. [再現手順](reproduction.md) のV4を専用checkoutで追試する。正常版と変異版の対象テストイベント、子の実際のSIGKILL、応答列と復旧通番、`ACK_PREFIX_MISSING` の固有診断を原ログと比較する。差分で変異が子の試験コードに限られることを確認する。
4. 受入を妨げる指摘と適用限界を記録し、対象SHAとともに利用者へ渡す。正式受入と統合操作は利用者の承認後に行う。

### Gitに含めるファイル

`261201/` のREADME、AGENTS.md、作業・設計・受入・再現の文書、TLA+と設定、反例fixture、Go回帰のソースと実行スクリプト、対象版と結果を再照合できる `evidence/` をコミット候補とする。ルートREADMEへの一覧追加は統合担当が行う。

固定DBの専用checkout、生成したDBファイル、Goキャッシュ、TLCの状態ファイル、判定器の一時入力、日本語検査の作業コピーは専用一時領域に置く。Gitには試験結果の原ログと照合に必要なハッシュを収録する。
