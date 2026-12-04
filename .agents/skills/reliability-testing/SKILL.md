---
name: reliability-testing
description: 状態を持つ処理、永続化・復旧、実行期限、重要な判定器の試験と、反例・障害からの回帰を扱う。
---

# 状態遷移・永続化・復旧の検証

DB、ACK、checkpointの確定や復旧、期限、数値計算や求解結果の公開判定を設計・試験するときに使います。単純な入力検査は通常の対象試験で確認します。

## 手順

1. [共通指示](../../../AGENTS.md)、対象の仕様と [状態遷移と観測点](../../../docs/engineering/testing-and-reliability.md#状態遷移と観測点) を読みます。対象版、故障モデル、成功応答、停止点、許容する復旧結果を固定します。
2. [期待値と対照試験](../../../docs/engineering/testing-and-reliability.md#期待値の根拠と検証範囲)に従い、仕様から期待値を作り、正常版と変異版の結果・失敗理由・原出力を保存します。状態の網羅には[形式検証](../../../docs/engineering/formal-verification.md)、求解結果の判定には[数理最適化の設計と検証](../../../docs/engineering/optimization-engineering.md)を参照します。
3. [停止点](../../../docs/engineering/testing-and-reliability.md#停止点複合io障害並行操作)、[世代の確定](../../../docs/engineering/testing-and-reliability.md#世代ファイルの確定と復旧)、[期限とプロセス境界](../../../docs/engineering/testing-and-reliability.md#期限とプロセス境界)から必要な試験を選びます。障害前後の状態と再試行を比べ、[証跡の再利用条件](../../../docs/engineering/development-workflow.md#mvpの完了と検証の再利用)を照合します。

共有環境への障害注入や実機停止などに必要な承認を確認します。隔離・権限が足りない、上限に達した、失敗理由を識別できない場合は、該当試験を止めて証跡を保存します。

報告には対象版と故障モデル、到達性や回帰の結果、判定器の制約、未検証範囲を含めます。
