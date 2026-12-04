# 開発の進め方

企画、設計変更、並列作業、PRの受入に使います。

## 受入条件と目標値

必須条件、計測目標、対象外を分け、試験と記録を各条件に対応づけます。条件の追加には根拠と影響を示して合意します。CI Runnerの復旧45秒は仮目標で、超過した実測と、同じrunの引き継ぎ・旧token拒否の結果を個別に判定しました。 [元計画](../../261014/plan_ci_runner.md)・[P5の実測と受入](../../261117/ci_runner/docs/p5-validation.md)

言語処理系では実装前に文法、評価順、診断、資源上限を定め、仕様から正例と負例の期待値を求めます。 [元計画](../../261014/plan_language_vm.md)・[言語仕様](../../261126/docs/language_spec.md)・[固定期待値](../../261126/examples/expected.json)

技術判定、独立レビュー、利用者の正式受入は、対象SHAと結果を別々に記録します。次の工程は必要な結果、証跡、個別承認がそろえば開始できます。両LabはG2を正式保留したまま始め、MiniLMのL0はV4を待たずに進めました。GPU本学習には採用構成の予備試験と別の承認が必要でした。 [共通準備の受入](../../261130/work_log.md#g3の正式受入2026-12-03)・[PR #17](https://github.com/kenobix/Claude_practice/pull/17)・[PR #18](https://github.com/kenobix/Claude_practice/pull/18)

## 変更に応じた検証範囲

失敗時の影響、復旧のしやすさ、既存証跡で確認できる範囲を、影響する作業ごとに判断します。

| 段階・対象 | 必須の確認 | 条件付きの確認・通常省ける作業 |
| --- | --- | --- |
| 軽量。誤字、コメント、表示文言 | 差分と意味。日本語の変更箇所は [文書の手順](japanese-writing.md) を使う。 | リンクや表示を変更した場合は確認する。契約と挙動に影響がなければ製品回帰、環境受入、独立レビューは通常省ける。 |
| 標準。通常のAPI変更（後方互換性のある追加など）、通常のUI変更、局所的な実装やリファクタリング | 変更した正常・異常・境界と関連する回帰。 | 影響が広い場合や計画で求める場合は独立レビュー。対象外の回帰と環境の全面再検証は、対応する前提が変わらなければ通常省ける。 |
| 厳格。既存利用者との互換性を損なう変更、重要な保証条件の変更、認証・認可や権限境界、永続化・復旧、状態や資源が競合する並行処理、機密情報、外部送信、GPU本学習、最終Test | 条件・入力を固定し、該当する失敗と復旧・停止を検証する。影響範囲を独立レビューし、必要な個別承認を確認する。 | 実行・送信の対象と権限、公開物の利用条件、環境の必要な境界を操作に応じて確認する。無関係な経路、同条件で受入済みの試験、単発評価の再実行は通常省ける。 |

全段階で既存の必須条件、利用者承認、権限設定、安全上の制約を守ります。想定していた影響範囲や失敗時の影響が変わったら、表に従って検証レベルを選び直します。API契約を変更する場合も、後方互換性と失敗時の影響で判定します。API追加に厳格の条件に当たる処理が含まれる場合は、その影響範囲を厳格に検証します。証跡は [再利用条件](#mvpの完了と検証の再利用) に従います。必要な承認、権限、必須条件、対象の同一性を確認できない操作は保留します。 [停止後の引継ぎ](environment-and-operations.md#操作が止まったとき)

個別承認の時点と工程の依存を保てる場合は、同じ差分・証跡で判定できるレビューやPR更新をまとめます。工数を見直すときは、承認・レビュー待ち、実行、証跡照合で計測できた時間を使います。MiniLMの限定再レビューはL0〜L3とCPU回帰を保存済みの結果で照合し、必要なL4測定だけを行いました。 [PR #17の限定再レビュー](https://github.com/kenobix/Claude_practice/pull/17)

## 永続状態の遷移を決める

状態遷移表と、複数経路に共通する保留・異常停止の判断は [状態遷移と観測点](testing-and-reliability.md#状態遷移と観測点) を参照してください。

## 並列開発と引き継ぎ

並行案件はブランチとworktreeを分け、始点のSHA、担当パス、共有ファイルの変更順を決めます。worktree間で共有するGit参照と共通ファイルは統合担当が調整します。依存を小さく切り出せる場合は先行PRを使えます。CI Runnerではレビュー済みfixtureを先行公開し、その後に取得経路を検証しました。 [CI Runnerの作業ログ](../../261117/work_log.md)・[先行PR #4](https://github.com/kenobix/Claude_practice/pull/4)・[担当とGitの境界](../../261130/g1_environment_runbook.md#実運用と後続工程)

共有ファイルの競合は最新mainと担当分を照合して解消します。共同編集アプリではVM統合後のREADMEを基準に、担当の一覧行と受入記録を追加しました。 [mainの取り込み](https://github.com/kenobix/Claude_practice/commit/5fa3bea814e05c33cdaf2feac9e086cb86ffd1d7)・[最終コミット](https://github.com/kenobix/Claude_practice/commit/2f109c874f308112d3fe0580be27c98e6c636a4a)

## 独立レビューと修正後の再確認

独立レビューでは担当を分け、契約、対象SHA、再現条件と証跡を渡します。テストやCIが通った後も、仕様に違反する入力や状態が拒否されるかを確かめます。修正後は新しいSHAを指定し、元の再現条件と影響する回帰を確認します。新しい処理経路が増えたらそこに入るデータの組み合わせも試します。非同期UIのタイムアウトは対象IDと完了条件を観測し、製品と試験の原因を切り分けます。 [KVエンジンの診断・Close・symlinkの指摘](../../261118/kv-engine/docs/mvp-acceptance.md)・[PR #2](https://github.com/kenobix/Claude_practice/pull/2)・[共同編集の再確認](lessons-learned.md#共同編集アプリの修正後に残った下書き復元の不具合)・[VMの事例](lessons-learned.md#自作vmで見落とした停止命令の条件)

指摘は発生条件と影響に応じて Critical（重大かつ回復困難）、High（主要契約の破綻）、Medium（修正を要する限定的な仕様違反など）、Low（小さな影響や確認範囲の制約など）を目安に分類します。必須条件を満たさない場合は修正や合意した対応まで保留し、残存リスクは影響・範囲・受入判断を記録します。MiniLMはtrainの来歴確認とcheckpointの世代消失を修正し、承認原証跡の不足は利用者が受け入れました。 [PR #17](https://github.com/kenobix/Claude_practice/pull/17)

## PRの統合と最新状態

リモートとローカルの完全SHA・履歴を照合し、未コミット差分を保全します。同期対象がクリーンでfast-forwardできる場合はその方法で更新し、分岐や他担当の差分は統合担当と扱いを決めます。 [共通準備の統合後の確認](../../261130/g1_environment_runbook.md#共通準備の統合後に並列開発を始める)

マージ直前にベース、差分、承認HEAD、必要なCIの対象SHA・ジョブ・結果、競合を照合します。期待HEADを渡せる場合は指定します。ベースやHEADが動いた場合は影響を再確認します。マージ方式に応じた親・履歴と期待ツリーを確認し、古いDraft本文と現在の状態を区別します。CIが通ったことと、対象の製品回帰が実行され受入条件を満たしたことは個別に判定します。 [PR #7](https://github.com/kenobix/Claude_practice/pull/7)・[PR #8](https://github.com/kenobix/Claude_practice/pull/8)・[System Verificationのマージ](https://github.com/kenobix/Claude_practice/commit/95bac2830ed14b0c61bb8e82db183c89f671bd9e)・[MiniLMのマージ](https://github.com/kenobix/Claude_practice/commit/1de0bb7be2199b727a8fc467073f1814125cda5e)

公開時は配信されたページ、リンク、主要アセットも確認します。ファイル同期ソフトでは承認HEADとマージ後のツリーを照合し、専用CI、Pagesの対象SHAと実際のHTML・CSS・動画まで確認しました。 [PR #13](https://github.com/kenobix/Claude_practice/pull/13)・[専用CI](https://github.com/kenobix/Claude_practice/actions/runs/46331606905)・[Pagesデプロイ](https://github.com/kenobix/Claude_practice/actions/runs/46331606403)・[公開ページ](https://kenobix.github.io/Claude_practice/261128/)

## 性能測定の条件

入力、環境、計測区間、比較条件を固定し、合否は事前条件で判定します。段階別の中央値の合計は、試行ごとに求めた全体時間の中央値と一致するとは限りません。自作VMでは命令列検査を実行時間から除き、全体時間に含めました。速度はMVPの合格条件に含めず、Pythonの起動、ファイル読取り、UTF-8のデコードは計測対象外でした。 [計測方法](../../261126/docs/benchmark.md)・[計測実装](../../261126/tools/benchmark.py)

## MVPの完了と検証の再利用

受入表に、証跡を取得した版・独立レビュー対象・承認HEAD・マージのSHA、試験ID、関連するコード・設定・入力・依存・環境を結びつけます。証跡一覧は一つを正本とし、引継ぎから参照します。内容や配置を変えた証跡は該当分の指紋を照合します。

結果を再利用できるのは、観測した経路、判定器、前提、計測区間、受入条件が同じか、差分がそれらに影響しないと説明できる場合です。再確認は影響した範囲に絞ります。旧計測を取得時の記録として使う場合は採取版を明記し、確定版の性能を述べる必要がある場合は版の対応を立証できなければ対象だけを再計測します。単発の最終Testは保存済みの証跡で照合し、不足する主張を未確認とします。計画外の追加機能・公開試験は別の依頼で扱います。

- PCAP Analyzerは新規環境の受入と、保存済み独立比較・計測の照合を分けました。 [元計画](../../261014/plan_pcap_analyzer.md)・[MVP受入](../../261119/pcap_analyzer/docs/mvp_acceptance.md)・[PR #5](https://github.com/kenobix/Claude_practice/pull/5)
- ファイル同期ソフトでは対象ディレクトリ内が文書差分だけだったため独立試験を再利用しました。main取り込みによる他ディレクトリとREADMEの差分は別途照合し、旧計測を取得時の観測として採用しました。現行版の実演はIDとポートをそろえて再確認しました。 [承認HEADまでの比較](https://github.com/kenobix/Claude_practice/compare/a7f7c6d4036f9c8a63874628aa9d5a8515124918...a5766d3649af1dad80b857b93cbdd2f8387660a9)・[PR #13](https://github.com/kenobix/Claude_practice/pull/13)・[回帰結果](../../261128/file-sync/docs/acceptance.md#容量待ち中に再編集した場合の回帰結果)・[計測条件](../../261128/file-sync/docs/measurements.md)
- 共同編集アプリでは、手動IME試験に下書き復元の修正が影響しないことを差分で確かめ、利用者が再利用を判断しました。計測・動画は取得時の記録として採用しました。 [計測と動画](../../261125/docs/experiments.md#デモ動画と再現手順)・[IME手動試験](../../261125/docs/acceptance.md#windowsでの日本語imeの手動確認)・[最終受入](../../261125/work_log.md#2026-11-28-mvpの最終受入)・[最終CI](https://github.com/kenobix/Claude_practice/actions/runs/46088723625)
- System VerificationはV0再開時に基準回帰を実行し、V4着手時には前段の原ログと指紋で着手条件を確認しました。MiniLMは計測時の版と最終承認HEADを記録し、L4の対象計測だけをやり直しました。 [V0とV4の受入](../../261201/docs/acceptance.md)・[MiniLMの限定再レビュー](https://github.com/kenobix/Claude_practice/pull/17)
