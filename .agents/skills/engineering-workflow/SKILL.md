---
name: engineering-workflow
description: 新規開発・重要な設計変更の受入条件、継続指示、並列作業、独立レビュー、PR統合、完了後の共通知見更新を扱う。
---

# 開発計画・レビュー・統合

工程をまたぐ判断、レビュー・統合、知見の整理に使います。誤字や通常の局所修正だけなら、共通指示と該当する検証範囲を確認します。

## 手順

1. [共通指示](../../../AGENTS.md)と計画の正本から、成果物、必須条件、次工程の依存、[承認と停止の条件](../../../docs/engineering/development-workflow.md#プロジェクト単位の継続指示)を確かめます。[検証範囲](../../../docs/engineering/development-workflow.md#変更に応じた検証範囲)を選び、環境は[着手確認](../../../docs/engineering/environment-and-operations.md#検証済み環境の再利用と着手確認)、モデルや求解を扱う場合は[数理最適化の設計と検証](../../../docs/engineering/optimization-engineering.md)から必要な節を読みます。
2. [並行案件の担当範囲](../../../docs/engineering/development-workflow.md#並列開発と引き継ぎ)を必要に応じて照合し、承認済みの範囲で実装・試験・工程移行・作業ブランチ公開を進めます。長い案件では対応する経路でGoalを使い、節目の記録から再開します。[作業状態](../../../docs/engineering/environment-and-operations.md#操作が止まったとき)を節目で保存します。[独立レビュー](../../../docs/engineering/development-workflow.md#独立レビューと修正後の再確認)が必要なら差分と証跡を固定し、別担当に渡します。修正後は影響範囲を再確認します。
3. [公開・統合条件](../../../docs/engineering/development-workflow.md#prの統合と最新状態)を照合し、公開版とレビュー対象の同一性を確認します。事前委任されたPRは、[自動受入条件](../../../docs/engineering/development-workflow.md#条件付きの自動受入)を満たせば、対象SHAと根拠を「事前委任に基づく自動受入」として記録し、PRを統合します。同期、必要なCI・Pages配信を確認して残りの承認済み工程を続けます。完了時は[知見の追加と更新](../../../docs/engineering/README.md#知見の追加と更新)に従います。

プロダクトの追加や公開物の更新には、[プロダクトの配置と公開](../../../docs/engineering/development-workflow.md#プロダクトの配置と公開)を適用します。

計画版に対する利用者承認と、必要な実行基盤の操作審査を操作前に確認します。利用者が別途指定した個別承認、既存計画の承認条件、実行基盤やGitHubが利用者本人に求める承認を確認します。対象・権限・承認・必須条件を確認できない操作は保留し、[中断時の引継ぎ](../../../docs/engineering/environment-and-operations.md#操作が止まったとき)を使います。

報告には成果物、対象SHAとPR、検証と再利用した証跡、正式受入、残存リスク、引継ぎ事項を含めます。
