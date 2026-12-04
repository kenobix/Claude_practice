---
name: engineering-workflow
description: 新規開発・重要な設計変更の受入条件、並列作業、独立レビュー、PR統合、完了後の共通知見更新を扱う。
---

# 開発計画・レビュー・統合

工程をまたぐ判断、レビュー・統合、知見の整理に使います。誤字や通常の局所修正だけなら、共通指示と該当する検証範囲を確認します。

## 手順

1. [共通指示](../../../AGENTS.md)と対象の計画を読み、成果物・必須条件・次工程の依存を特定します。[検証範囲](../../../docs/engineering/development-workflow.md#変更に応じた検証範囲)を選びます。後方互換性のある通常のAPI追加は標準とし、厳格の条件に当たる処理があれば、その影響範囲を厳格に扱います。環境が関わる場合は[着手確認](../../../docs/engineering/environment-and-operations.md#検証済み環境の再利用と着手確認)へ進みます。
2. 並行作業は [担当と共有範囲](../../../docs/engineering/development-workflow.md#並列開発と引き継ぎ)、受入は [独立レビュー](../../../docs/engineering/development-workflow.md#独立レビューと修正後の再確認) を参照します。必須条件の試験と証跡を対象SHAに対応づけ、技術判定と正式受入を記録します。
3. PR操作の前に [統合の条件](../../../docs/engineering/development-workflow.md#prの統合と最新状態) を照合します。完了時は [知見の追加と更新](../../../docs/engineering/README.md#知見の追加と更新) に従います。

正式受入・公開・マージなど、必要な承認を操作前に確認します。対象・権限・承認・必須条件を確認できない操作は保留し、[中断時の引継ぎ](../../../docs/engineering/environment-and-operations.md#操作が止まったとき)を使います。

報告には成果物、対象SHAとPR、検証と再利用した証跡、正式受入、残存リスク、引継ぎ事項を含めます。
