# 共通技術資料

作業に該当する行を選び、必要な節だけを読んでください。

| 作業 | 読む資料 |
| --- | --- |
| 技術用語の意味、製品ごとの使い方 | [初学者向け技術用語集](glossary.md)・[日付別の確認一覧](glossary-coverage.md) |
| 新規企画の受入条件、継続指示、並列開発、独立レビュー、PRの確認 | [開発の進め方](development-workflow.md) |
| プロダクトの配置、README・公開カタログ・Pagesの保守 | [プロダクトの配置と公開](development-workflow.md#プロダクトの配置と公開) |
| Workerの競合や再試行、Webhook受付、永続化、復旧 | [テストと信頼性](testing-and-reliability.md) |
| 永続状態を持つ処理の設計、受理後の反映、容量待ちからの復旧 | [状態遷移の設計](testing-and-reliability.md#状態遷移と観測点)・[個別保留と全体停止](testing-and-reliability.md#個別保留と全体停止) |
| 共同編集や同期の設計、再接続、権限失効、下書きの復元 | [テストと信頼性](testing-and-reliability.md#同期する本文と削除の検証) |
| 言語処理系や解析器の設計、ソース位置、資源上限、独立期待値 | [入力の扱いと位置](testing-and-reliability.md#解析の対象範囲と途中結果)・[期待値と検証範囲](testing-and-reliability.md#期待値の根拠と検証範囲) |
| SQLの解析、実行計画、結合と索引の比較 | [SQLの実行計画と結果の照合](testing-and-reliability.md#sqlの実行計画と結果の照合) |
| ブラウザの入力試験、OSのIME | [ブラウザとOSの入力試験](testing-and-reliability.md#ブラウザとosの入力試験) |
| Dockerの権限・容量・後片付け、公開トンネルや外部サービスを使う試験 | [実行環境と運用](environment-and-operations.md) |
| WALデータベースのバックアップと復元、旧端末の再参加 | [バックアップと復元](environment-and-operations.md#walデータベースのバックアップと復元) |
| 同期ルートの重複、ファイルとDBの容量上限 | [ファイルシステムの境界と容量](environment-and-operations.md#ファイルシステムの境界と容量) |
| 分散合意、ログ複製、成功応答と分断からの回復 | [分散合意の確定と成功応答](testing-and-reliability.md#分散合意の確定と成功応答) |
| 状態モデル、TLA+による有限探索、反例から作る実装回帰 | [形式検証と反例からの回帰試験](formal-verification.md) |
| 世代ファイルの切替、保存中断、容量不足、再試行 | [世代ファイルの確定と復旧](testing-and-reliability.md#世代ファイルの確定と復旧) |
| 数理最適化のモデル、整数精度、独立検査、終了状態、比較と再求解 | [数理最適化の設計と検証](optimization-engineering.md) |
| 学習データ、Tokenizer、モデル、checkpoint、最終評価、KV Cache | [機械学習の実装・学習・評価](ml-engineering.md) |
| CPUの実行計画、活性バッファー再利用、重み量子化 | [CPU実行計画と重み量子化](ml-engineering.md#cpu実行計画と重み量子化) |
| GPUの局所性能とforward、勾配の累積・安定性 | [GPU演算と呼出元の性能](ml-engineering.md#gpu演算と呼出元の性能)・[逆モード自動微分](ml-engineering.md#逆モード自動微分と数値安定性) |
| ストリーム集計の状態・時刻、検索索引とTop-kの正確性 | [イベント時刻と窓](testing-and-reliability.md#イベント時刻とメモリ内の窓)・[検索索引とランキング](testing-and-reliability.md#検索索引とランキングの検証) |
| RAGの評価、PDFの出典、LCEL | [検索と回答を別々に検証する](testing-and-reliability.md#ragの検索と回答を別々に検証する) |
| レポートのタイムゾーン、複合検索、履歴を保つ保存形式の変更 | [時刻集計とデータ互換性](testing-and-reliability.md#時刻集計とデータ互換性) |
| stdioで公開するMCPツールの契約と互換性 | [stdioで公開するMCPツール](testing-and-reliability.md#stdioで公開するmcpツール) |
| エージェントの計測、モデル選択、共通作業と試行の帰属 | [開発運用の効果を測る](development-workflow.md#開発運用の効果を測る)・[第3期の総括](../../261204/README.md#第3期の総括) |
| 環境の再利用と着手確認、エージェントの実効権限 | [環境の再利用](environment-and-operations.md#検証済み環境の再利用と着手確認)・[実効権限](environment-and-operations.md#操作経路ごとの実効権限) |
| GPUの予備試験、起動・待機と子プロセスの停止 | [長時間ジョブの環境受入と停止](environment-and-operations.md#長時間ジョブの環境受入と停止) |
| 権限拒否・実行の中断、証跡を使った再開、公開の引継ぎ | [操作が止まったとき](environment-and-operations.md#操作が止まったとき)・[確認付きのGit公開](environment-and-operations.md#確認付きのgit公開) |
| 変更の影響に応じた試験・レビューの範囲 | [変更に応じた検証範囲](development-workflow.md#変更に応じた検証範囲) |
| 日本語の技術文書やUI文言を書く、推敲する、レビューする | [日本語技術文書の書き方](japanese-writing.md) |
| 技術文書での条件の欠落、CI通過後の仕様の不具合、回帰試験のタイムアウトを調べる | [失敗事例](lessons-learned.md) |

## 知見の追加と更新

1. 実装・試験・受入から、別の案件で使える知見を拾います。
2. 索引と既存項目を照合し、該当箇所を更新します。既存項目に収まらない場合は、新しい節を追加します。
3. 重複や矛盾、古い手順を調べ、該当する正本と参照を整理します。事実、実測、推測、未検証を区別し、適用条件・原因・対策・確認方法・保証範囲と出典を保ちます。AIの報告は差分や記録で裏づけます。
4. 作業固有の経緯と証跡は元の記録へリンクします。索引とSkillの選択条件・参照先に影響がある場合は合わせて更新します。
