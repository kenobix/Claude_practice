# 第2期開発計画

5企画の着手条件と、完了を判断するための証拠をまとめた。最初はG0で第1期の残件と利用できる予算を確認する。第1期の受入と次期の実行承認は別に記録する。

| 文書 | 読む目的 |
|---|---|
| [全体計画](next_project_plan.md) | 第1期の終了点、採否、開発順、共通予算、承認 |
| [開発環境](plan_development_environment.md) | スキル・ツールの調査版、導入区分、GPU予備試験 |
| [形式検証](plan_system_verification.md) | DBの応答境界、有限探索、反例からの回帰 |
| [MiniLM](plan_minilm_lab.md) | データ、学習・保存、評価、推論と計算量 |
| [最適化](plan_optimization_lab.md) | 勤務シフトの制約、独立検査、厳密解との比較 |
| [Agent Benchmark](plan_agent_benchmark.md) | 任意の2条件×3課題、費用と採点 |
| [Agent Guard](plan_agent_guard.md) | 隔離、承認・実行の順序、監査障害からの復旧 |
| [リスク台帳](risk_register.md) | 工程別の検知・停止・再開条件 |
| [レビュー報告](review_report.md) | v3.0との対応、指摘、修正、判定 |
| [作業記録](work_log.md) | 調査版、情報源、検査範囲 |

背景は[第1期計画](../261014/README.md)と[共通技術資料](https://github.com/kenobix/Claude_practice/tree/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/docs/engineering)を参照する。

## 次回Codexに渡すG0限定プロンプト

> 261130の全体計画、環境計画、リスク台帳を読み、G0だけを実行してください。現在のGitHub main・PR #13・受入対象の完全SHAとその後の差分を確認し、ローカルHEAD、追跡参照、未コミット差分、worktreeを全体計画のG0手順に沿って照合してください。既存の作業を保全し、新規作業の基準SHAを報告してください。Windows/WSL2、GPU・ドライバ、Python・PyTorch、空き容量、クライアントと既存スキルの版・認識範囲を確認し、取得できない項目は未確認としてください。秘密値や個人情報を出力しないでください。第1期の残件、利用可能時間・追加費用・GPU時間・ストレージの暫定予算と承認項目、関連リスク、G1で予定する差分を報告してください。設定変更、インストール、GPU実験、実装、commit、push、PR作成は行わず、G0の判定と利用者の判断事項を提示して終了してください。
