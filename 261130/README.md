# 第2期開発計画

第2期の主力である261201 System Verification Labと261202 MiniLM Labを、共通工程の後にGit worktreeで並列開発する計画をまとめた。G0の受入、第2期計画のレビュー・承認・main統合、共通G1、G2の保留、共通G3の順に進める。最適化は両企画の受入または承認済み正式保留後、Agent GuardはG7で別途判断する。第1期の受入と第2期の実行承認は別に記録する。

| 文書 | 読む目的 |
|---|---|
| [全体計画](next_project_plan.md) | 第1期の終了点、採否、開発順、共通予算、承認 |
| [開発環境](plan_development_environment.md) | スキル・ツールの調査版、導入区分、GPU予備試験 |
| [形式検証](plan_system_verification.md) | DBの応答境界、有限探索、反例からの回帰 |
| [MiniLM](plan_minilm_lab.md) | データ、学習・保存、評価、推論と計算量 |
| [最適化](plan_optimization_lab.md) | 勤務シフトの制約、独立検査、厳密解との比較 |
| [Agent Benchmark](plan_agent_benchmark.md) | G2で保留中の2条件×3課題、費用と採点 |
| [Agent Guard](plan_agent_guard.md) | G7まで保留。隔離、承認・実行の順序、監査障害からの復旧 |
| [リスク台帳](risk_register.md) | 工程別の検知・停止・再開条件 |
| [レビュー報告](review_report.md) | v3.0との対応、指摘、修正、判定 |
| [作業記録](work_log.md) | 調査版、情報源、検査範囲 |

背景は[第1期計画](../261014/README.md)と[共通技術資料](https://github.com/kenobix/Claude_practice/tree/f3c3bbdf76c1be6493f3d935cbac77dfd5889514/docs/engineering)を参照する。

## 並列開発の作業境界

| プロジェクト | ブランチ | worktree | 書き込み範囲 |
|---|---|---|---|
| 261201 System Verification Lab | `feat/system-verification` | `~/projects/Claude_practice-261201` | `261201/` |
| 261202 MiniLM Lab | `feat/minilm-lab` | `~/projects/Claude_practice-261202` | `261202/` |

共通環境の整備とG3は一度だけ行う。プロジェクト固有の依存環境は分ける。ルートREADME、共通スキル、共通技術資料、261130の計画書は両プロジェクトの担当が同時に変更しない。DBエンジンの変異・回帰試験は専用の試験用checkoutで行う。GPUジョブは常に1件とする。
