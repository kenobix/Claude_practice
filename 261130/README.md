# 第2期開発計画

第2期の主力である261201 System Verification Labと261202 MiniLM Labを、共通工程の後にGit worktreeで並列開発する。G0の受入、第2期計画のレビュー・承認・main統合、共通G1の受入、G2の正式保留記録、共通G3の合否記録の順に進める。G0は受入済み、G1は改定基準で受入済み、G2は正式保留、G3は正式受入済み。共通準備をmainへ統合した完全SHAから、承認後にV0・L0を開始する。G3が不合格でもV0とL0・L1のCPU範囲は実施できる。第1期の受入と第2期の実行承認は別に記録する。

最適化は両企画の受入または承認済み正式保留後に別途判断する。G7へ進むにはO4の受入、検査済み結果、比較表が必要となる。主力に正式保留があれば、G7ではその再開または今回の終了だけを判断する。Agent GuardにはG7での別途採択が必要となる。

2026年12月4日に利用者が261201 System Verification Labと261202 MiniLM Labの正式受入、PR #18・#17のmain統合を確認し、[261204 Optimization Lab](../261204/)の着手を承認した。着手時の基準はPR #19統合後の `bc5a13351cf3a37f9a802d573368accacf90e7c4`。着手時はO0の技術検証と独立レビューへの引継ぎまでを対象とした。

## 現在の進捗

| 企画・工程 | 状態 |
| --- | --- |
| System Verification Lab | 正式受入・main統合済み。[PR #18](https://github.com/kenobix/Claude_practice/pull/18) |
| MiniLM Lab | 正式受入・main統合済み。[PR #17](https://github.com/kenobix/Claude_practice/pull/17) |
| Optimization Lab | O0・O1・O3・O4を正式受入し、main統合済み。O2は承認済み省略。[PR #20](https://github.com/kenobix/Claude_practice/pull/20) |
| G7 | 未実施 |
| Agent Benchmark | G2で正式保留。[保留記録](work_log.md#g2-agent-benchmarkの正式保留2026-12-03) |
| Agent Guard | G7まで保留 |

## 計画と記録

| 文書 | 読む目的 |
|---|---|
| [全体計画](next_project_plan.md) | 第1期の終了点、採否、開発順、共通予算、承認 |
| [開発環境](plan_development_environment.md) | スキル・ツールの調査版、導入区分、GPU予備試験 |
| [形式検証](plan_system_verification.md) | DBの応答境界、有限探索、反例からの回帰 |
| [MiniLM](plan_minilm_lab.md) | データ、学習・保存、評価、推論と計算量 |
| [最適化](plan_optimization_lab.md) | 勤務シフトの制約、独立検査、厳密解との比較 |
| [Agent Benchmark](plan_agent_benchmark.md) | G2で正式保留を記録。B0は保留解除と別途開始承認後に適用 |
| [Agent Guard](plan_agent_guard.md) | G7まで保留。隔離、承認・実行の順序、監査障害からの復旧 |
| [リスク台帳](risk_register.md) | 工程別の検知・停止・再開条件 |
| [過去のレビュー報告](review_report.md) | 対象は並列化前の[基準mainの計画](https://github.com/kenobix/Claude_practice/tree/f3c3bbdf76c1be6493f3d935cbac77dfd5889514/261130)。並列化後の計画は対象外 |
| [作業記録](work_log.md) | 調査版、情報源、G0〜G3の判断と証跡 |
| [並列開発の開始手順](g1_environment_runbook.md#共通準備の統合後に並列開発を始める) | 当時の共通開始SHA、worktree、企画別の固定プロンプト |

背景は[第1期計画](../261014/README.md)と[共通技術資料](https://github.com/kenobix/Claude_practice/tree/f3c3bbdf76c1be6493f3d935cbac77dfd5889514/docs/engineering)を参照する。

## 並列開発の作業境界

| プロジェクト | ブランチ | worktree | 書き込み範囲 |
|---|---|---|---|
| 261201 System Verification Lab | `feat/system-verification` | `~/projects/Claude_practice-261201` | `261201/` |
| 261202 MiniLM Lab | `feat/minilm-lab` | `~/projects/Claude_practice-261202` | `261202/` |

共通環境の整備とG3は両企画で共有し、プロジェクト固有の依存環境は分ける。通常開発ではVS Code Remote WSLとCodex標準サンドボックスを使う。メインウィンドウで共通計画・進捗・Git統合を扱い、各企画は専用worktreeを別々のウィンドウで開き、独立したCodexセッションで進める。強制隔離が必要な作業は、該当工程の開始前に境界を検証する。 [運用・復旧手順](g1_environment_runbook.md#実運用と後続工程)

ルートREADME、共通スキル、共通技術資料、261130の計画書の変更は、担当を1人決めて共通変更用のPRで扱う。DBエンジンの変異・回帰試験は専用の試験用checkoutで行う。GPUジョブは同時に最大1件とする。
