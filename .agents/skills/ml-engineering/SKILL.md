---
name: ml-engineering
description: 学習データ、Tokenizer、モデル、GPU学習と再開、最終評価、KV Cacheや推論性能の検証を扱う。
---

# 機械学習の実装と受入

学習・評価・推論の変更に使います。学習や推論経路に触れないUI・文言変更は対象外です。

## 手順

1. [共通指示](../../../AGENTS.md)、計画、データ利用条件を読み、[機械学習の共通資料](../../../docs/engineering/ml-engineering.md)から対象工程を選びます。入力の承認・分割・指紋を確かめ、Tokenizerやモデルの変更には対象のCPU試験を行います。
2. GPU学習は [環境の再利用](../../../docs/engineering/environment-and-operations.md#検証済み環境の再利用と着手確認) と [停止の条件](../../../docs/engineering/environment-and-operations.md#長時間ジョブの環境受入と停止) を確認し、採用構成に必要な数値・資源・再開の試験を選びます。checkpointの保存方式を変える場合は [世代の確定](../../../docs/engineering/testing-and-reliability.md#世代ファイルの確定と復旧) も参照します。
3. 最終評価は [モデル選択と最終評価](../../../docs/engineering/ml-engineering.md#モデル選択と最終評価)、推論は [推論と性能計測](../../../docs/engineering/ml-engineering.md#推論の正しさと性能計測) の判定を使います。

データ利用、GPU枠、最終Test、公開・外部送信に必要な承認を操作別に確認します。承認、入力の同一性、前工程の必須条件を確認できない、凍結後に条件が変わる、資源や時間の上限に達する場合は該当操作を止めます。

報告には固定条件、実施済み検証と再利用した証跡、適用する分布・環境と未検証事項を含めます。
