# 用語集の確認一覧

[共通用語集](glossary.md)へ戻る。

調査の起点は `main` の `17b791dbe39a5575422ab3ee57b10424c0a4376b` です。対象はGitで管理されている日付ディレクトリ39件です。各行の資料と該当する実装・試験を照らし合わせ、用語の意味や保証の範囲を確認しました。依存パッケージ、生成済みファイル、長い実行ログ、カード教材は、構成や用語の確認に必要な箇所を参照しています。

「整備済み」は既存の用語集や技術解説をそのまま使えるもの、「部分整備」は説明が仕様・READMEなどに散在しているもの、「未整備」は説明をまとめた入口がないものです。「対象外」は設定・計画などの記録を中心とするものです。区分は調査時点を示し、現在使う入口は右端に記載しています。

| ディレクトリ | 調査時点 | 確認した資料と用語 | 用語集の入口・対象外の理由 |
| --- | --- | --- | --- |
| 260330 | 未整備 | [ゲームループ](../../260330/claude_quest/game.py)、[状態](../../260330/claude_quest/state.py) | [Claude Quest](../../260330/glossary.md) |
| 260331 | 対象外 | [GitHub設定手順](../../260331/github_setup_guide.md)のPAT、push、履歴 | 設定と障害対応の記録。[共通のGit・開発用語](glossary.md#software)と[認証情報](glossary.md#network)を参照。 |
| 260401 | 対象外 | [コネクタの動作確認](../../260401/work_log.md)の連携、認可 | 外部サービスの接続確認記録。接続操作に関わる共通用語は[認証と認可](glossary.md#network)を参照。 |
| 260402 | 整備済み | [Compositionの実装](../../260402/src/Root.tsx)、[フレームから動画を作る流れ](../../260402/remotion_guide.md) | [Remotionの技術ガイド](../../260402/remotion_guide.md#remotionの主要api)を継続利用。 |
| 260405 | 対象外 | [リモート操作の作業ログ](../../260405/work_log.md)のRemote Control、セッション | 操作方法と当時の環境制約の記録。 |
| 260406 | 部分整備 | [構成](../../260406/dashboard/README.md)、[レポート・検索試験](../../260406/dashboard/backend/tests/reports-and-search.test.ts)のORM、期間境界 | [開発管理ダッシュボード](../../260406/dashboard/glossary.md) |
| 260413 | 部分整備 | [作業ログ](../../260413/work_log.md)、[サーバー](../../260413/mcp_server/server.py)のstdio、スキルのファイル参照 | [Skills MCP](../../260413/glossary.md) |
| 260427 | 対象外 | [Ollama・OpenClawの構成](../../260427/README.md)、[外部APIへの切り替え](../../260427/gemini-integration.md)のGateway、推論、ローカル実行 | 既存ソフトの構成・運用履歴。[言語モデルの共通用語](glossary.md#search)と[ローカルAI実験](../../261109/glossary.md)を参照。 |
| 260502 | 部分整備 | [設計ルール](../../260502/kenshin/README.md)、[UIキット](../../260502/kenshin/ui_kits/README.md)のデザイントークン、表示幅 | [デザインシステム](../../260502/kenshin/glossary.md) |
| 260510 | 整備済み | [Linux権限ラボ](../../260510/01_linux_permissions/index.html)のUID/GID、Capability、namespace | 既存の[教材内の解説](../../260510/01_linux_permissions/index.html)を継続利用。 |
| 260521 | 部分整備 | [チャット構成](../../260521/README.md)、[Gemini版](../../260521/gemini.html)のAPIキー、ブラウザー保存 | [静的チャットアプリ](../../260521/glossary.md) |
| 260525 | 部分整備 | [概念ガイド](../../260525/rag_learning_guide.md)、[検索](../../260525/rag/search.py)、[回答評価](../../260525/rag/evaluate.py)のチャンク、LCEL、順位融合 | [ローカルRAG](../../260525/glossary.md) |
| 260630 | 部分整備 | [設計ログ](../../260630/work_log.md)、[送信処理](../../260630/index.html)の `systemInstruction` | [システム指示付きチャット](../../260630/glossary.md) |
| 260701 | 部分整備 | [構成図](../../260701/README.md)、[シミュレーター](../../260701/simulate.py)のペルソナ、ターン、行動理由 | [AI箱庭シミュレーション](../../260701/glossary.md) |
| 260702 | 部分整備 | [作業ログ](../../260702/work_log.md)、[自作チェーン](../../260702/blockchain/blockchain.py)、[コントラクト試験](../../260702/hardhat/test/ProvenanceRegistry.test.js)のPoW、来歴 | [生成AI連携ブロックチェーン実験](../../260702/glossary.md) |
| 260804 | 部分整備 | [Stage 0〜14のロードマップ](../../260804/roadmap.md)、[MLP](../../260804/stage04/02_scratch_mlp_backprop.py)、[探索](../../260804/stage13/01_bfs_dfs_maze.py)などの演習 | [機械学習・深層学習の演習](../../260804/glossary.md) |
| 260805 | 対象外 | [公開方針](../../260805/hosting_policy.md)と[外部ツール調査](../../260805/agent_tools_research.md)の静的ホスティング、エージェント | ホスティングの判断資料と調査時点の外部候補を記録。[Webの共通用語](glossary.md#web)を参照。 |
| 260905 | 部分整備 | [アプリ仕様](../../260905/README.md)、[復習間隔](../../260905/js/srs.js)、[頻度の試験](../../260905/tests/deck-frequency.test.mjs) | [フラッシュカードアプリ](../../260905/glossary.md)。分野別カードは既存の教材を利用。 |
| 261014 | 対象外 | [移行と開発企画](../../261014/README.md)、[個別計画の入口](../../261014/next_project_plan.md)の受入条件、製品候補 | 方針と計画。実装固有の語は各製品で扱う。 |
| 261021 | 整備済み | [設計と用語集](../../261021/docs/architecture.md)、[証拠](../../261021/docs/evidence.md)の需要予測、品質ゲート、遅延ラベル、時計調査 | [既存の初学者向け用語集](../../261021/docs/architecture.md#glossary--初学者向け用語集)を継続利用。 |
| 261109 | 部分整備 | [実行環境](../../261109/environment.md)、[画像](../../261109/image_experiments.md)・[動画](../../261109/video_experiments.md)の生成実験、[CPU/GPUの比較スクリプト](../../261109/scripts/benchmark_ollama.py) | [ローカルAIと生成実験](../../261109/glossary.md) |
| 261117 | 部分整備 | [設計](../../261117/ci_runner/docs/design.md)、[回収の回帰試験](../../261117/ci_runner/tests/test_orphan_cleanup.py)のrun、attempt、lease | [CI Runner](../../261117/ci_runner/docs/glossary.md) |
| 261118 | 部分整備 | [ファイル形式](../../261118/kv-engine/docs/file-format.md)、[復旧処理](../../261118/kv-engine/internal/recovery/scan.go)の追記、同期、破損 | [永続KVエンジン](../../261118/kv-engine/docs/glossary.md) |
| 261119 | 部分整備 | [解析仕様](../../261119/pcap_analyzer/docs/spec.md)、[DNS窓の試験](../../261119/pcap_analyzer/tests/test_dns_windows.py)の捕捉長、フロー、照合窓 | [PCAP Analyzer](../../261119/pcap_analyzer/docs/glossary.md) |
| 261125 | 部分整備 | [設計](../../261125/docs/design.md)、[権限と保存](../../261125/docs/phase3-access.md)、[保存実装](../../261125/app/server/storage.ts)のCRDT、ACK、付与版 | [リアルタイム共同編集](../../261125/docs/glossary.md) |
| 261126 | 部分整備 | [言語仕様](../../261126/docs/language_spec.md)、[VM](../../261126/tiny_language/vm.py)、[回帰試験](../../261126/tests/test_phase4.py)の名前解決とステップ計数 | [自作言語とVM](../../261126/docs/glossary.md) |
| 261128 | 部分整備 | [同期API](../../261128/file-sync/docs/protocol.md)、[復元の試験](../../261128/file-sync/internal/hub/phase4_backup_test.go)の版・世代・削除 | [ファイル同期ソフト](../../261128/file-sync/docs/glossary.md) |
| 261130 | 対象外 | [第2期の計画](../../261130/README.md)と[共通環境の手順](../../261130/g1_environment_runbook.md)の環境確認、固定fixture | 計画、引き継ぎ、共通環境の事前検査。[実行環境と運用](environment-and-operations.md)を参照。 |
| 261201 | 部分整備 | [モデルの設計](../../261201/docs/design.md)、[固定DBとの対応](../../261201/docs/mapping.md)、[回帰試験](../../261201/regression/early_ack_linux_test.go)の不変条件、早期応答、接頭辞 | [System Verification Lab](../../261201/docs/glossary.md) |
| 261202 | 部分整備 | [学習と分割](../../261202/README.md)、[CPU推論](../../261202/docs/l4_inference.md)、[再開の試験](../../261202/tests/test_resume.py)のByte BPE、KV Cache、保存点 | [MiniLM Lab](../../261202/docs/glossary.md) |
| 261204 | 部分整備 | [GPU計測手順](../../261204/p0.md)、[分析](../../261204/work_log.md)、[監視と収集の試験](../../261204/tests/test_p0.py)の自己時間、カーネル、同期 | [GPU Performance Lab](../../261204/glossary.md)。Optimization Labは261205へ移行。 |
| 261205 | 部分整備 | [入力と検査](../../261205/docs/input-and-checker.md)、[CP-SAT](../../261205/docs/cp-sat.md)、[終了状態の試験](../../261205/tests/test_status.py)の制約、求解、下界 | [Optimization Lab](../../261205/docs/glossary.md) |
| 261206 | 部分整備 | [テンソル仕様](../../261206/tensor-spec.md)、[逆向きの試験](../../261206/tensor_tests/test_backward.py)の種勾配、共有辺、shape | [自動微分Lab](../../261206/glossary.md)。CPU推論・Raft・SQLは261210〜261212へ移行。 |
| 261207 | 部分整備 | [基準計測](../../261207/baseline.md)、[集計](../../261207/measure.py)、[集計試験](../../261207/test_measure.py)のキャッシュ内訳、欠測、利用枠 | [Token Efficiency Lab](../../261207/glossary.md) |
| 261208 | 部分整備 | [仕様](../../261208/README.md)、[集計実装](../../261208/stream_engine/engine.py)、[窓の試験](../../261208/tests/test_stream.py)の確定、重複、許容遅延 | [ストリーム集計器](../../261208/glossary.md) |
| 261209 | 部分整備 | [採点式](../../261209/README.md)、[索引](../../261209/search_engine/index.py)、[順位の試験](../../261209/tests/test_search.py)のBM25、Top-k | [検索エンジン](../../261209/glossary.md) |
| 261210 | 部分整備 | [仕様](../../261210/cpu-inference/spec.md)、[量子化の試験](../../261210/cpu-inference/tests/test_quantization.py)の実行順、活性、int8 | [CPU推論ランタイム](../../261210/cpu-inference/glossary.md) |
| 261211 | 部分整備 | [仕様](../../261211/raft-kv/spec.md)、[独立検査](../../261211/raft-kv/tests/audit.py)の任期、確定、適用、応答 | [分散KV・Raft](../../261211/raft-kv/glossary.md) |
| 261212 | 部分整備 | [仕様](../../261212/sql-executor/spec.md)、[差分試験](../../261212/sql-executor/tests/test_differential.py)の三値論理、索引、結合 | [自作SQL実行器](../../261212/sql-executor/glossary.md) |

## 日付ディレクトリ以外の共通資料

| 資料 | 調査時点 | 確認した内容と参照先 |
| --- | --- | --- |
| [共通技術資料](README.md) | 部分整備 | 開発運用、実効権限、テストと信頼性、形式検証、ML、最適化、日本語技術文書、失敗事例を確認。[共通用語集](glossary.md)を入口にし、各資料を設計・運用の詳細として参照。 |
| [第4期企画と品質監査](../phase4-quality-audit.md) | 対象外 | 企画の棚卸し、4製品の比較、品質監査を記録。各製品の用語集を参照。 |
| [実装演習](../katas/README.md) | 対象外 | 各製品の用語と仕様を題材にした演習。演習独自の用語集を設けず、演習から元の製品資料をたどる。 |
| [旧資料の案内](../phase4-inventory.md) | 対象外 | 移行元の案内は現在の配置へつなぐ。用語は移行先の製品に掲載。 |
