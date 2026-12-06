# Optimization Labの用語集

[決定変数・制約・目的関数・下界の共通定義](../../docs/engineering/glossary.md#numerical)も参照してください。

| 用語 | かんたんな説明と、勤務シフトでの例 |
| --- | --- |
| 必須制約（hard constraint）と違反重み（penalty weight） | 必須制約に違反した解は採用できません。希望休は担当者を割り当てたときの重みを目的値へ足して扱います。[入力と検査](input-and-checker.md) |
| 総当たり法（brute force）と貪欲法（greedy algorithm） | 総当たり法は小さな範囲で全候補を調べ、貪欲法は各段階で有利な選択を進めます。貪欲法で早番にAを選んで遅番が埋まらなくても、早番をB、遅番をAにできる場合があります。[固定例と実行方法](../README.md) |
| CP-SAT | OR-Toolsの整数求解器です。制約プログラミング（Constraint Programming、CP）と、真偽値の条件をすべて同時に満たせるかを調べるSAT（Boolean satisfiability）の解法を使います。このLabでは「誰をどの枠に割り当てるか」を0または1の変数で表します。[モデルと整数範囲](cp-sat.md) |
| 独立検査器（independent checker） | 求解器の出力を、元の入力で制約と整数目的値から再検査する処理です。制約に適合することの確認と、最適性の証明は別の判定です。[検査器](../src/shift/checker.py) |
| `FEASIBLE`、`OPTIMAL`、`INFEASIBLE`、`UNKNOWN` | 検査済みの実行可能解、最適性が証明された解、実行不能の証明、判定未確定をそれぞれ表します。貪欲法が解を発見できない場合は `SEARCH_FAILED` と記録します。[終了状態](o4-results.md) |
| 緩和（relaxation）とgap | 緩和は一部の制約を外して、解ける候補を増やすことです。O4は勤務枠ごとに安い候補を選んだ合計を下界とし、`(目的値 - 下界) / max(1, abs(目的値))` をgapとします。出力の求解状態はgapから書き換えません。[下界とgap](o4-results.md) |
