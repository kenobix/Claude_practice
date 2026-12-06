# 261205 Optimization Lab

[初学者向け用語集](docs/glossary.md)

現在の配置先は `261205` です。[正式受入時の版](https://github.com/kenobix/Claude_practice/tree/90e2246ed28234c39d5b608eeee271ca6886402d/261204) では `261204` にありました。

合成データから、必要人数と勤務条件を満たすシフトを求めます。希望休に勤務を割り当てた場合は違反重みを加え、合計が最小になる割当を探します。対象と工程ごとの受入条件は[既存計画](../261130/plan_optimization_lab.md)に従います。

O0では[入力形式と独立検査器](docs/input-and-checker.md)を実装しました。利用者がO0を正式受入し、O1では総当たり法と決定的な貪欲法を追加しました。[作業記録](work_log.md)

## O0を試す

Python 3.12とpytestを使います。O0の実行時依存はPython標準ライブラリです。G1で確認済みのpytest 9.2.0を使う場合は、リポジトリのルートから次を実行します。

```bash
(
  cd 261205 || exit 1
  PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
    "$HOME/.local/share/claude-practice/g1/261202/venv/bin/python" \
    -m pytest -q -p no:cacheprovider tests/test_checker.py
)
```

[固定入力](fixtures/tiny.json)は2人・1日・1枠で、必要人数は1人です。Aの希望休違反の重みは2、Bは0です。Bを1人割り当てると必須制約を満たし、目的値は0になります。Aを1人割り当てても必須制約を満たしますが、目的値は2です。

## O1を試す

リポジトリのルートから、O1の試験を実行します。

```bash
(
  cd 261205 || exit 1
  PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
    "$HOME/.local/share/claude-practice/g1/261202/venv/bin/python" \
    -m pytest -q -p no:cacheprovider tests/test_baselines.py
)
```

`shift.baselines.brute_force(problem_json)` は勤務可能な割当変数16個までを対象とし、最大65,536通りを列挙し、元JSONで独立検査を通過した候補の中から目的値が最小の割当を1つ返します。`OPTIMAL` と `INFEASIBLE` は全候補の検査を終えた場合の結果です。同じ目的値の最適解は複数あり得ます。

両方式は既定で30秒、`time_limit_seconds` で0〜30秒の制限を指定できます。子プロセスでJSON解析・探索・独立検査を行い、期限切れで実行中の子プロセスを終了して回収します。時間切れや総当たり法の変数数超過で打ち切ったときの結果は `UNKNOWN` です。時間切れの場合、割当・目的値・探索途中の候補数は返しません。

`shift.baselines.greedy(problem_json)` は日ID・シフトID順に枠を処理し、その枠に入れる従業員を希望休の重み、従業員IDの順に選びます。元JSONで独立検査を通過した割当を `FEASIBLE` として返し、埋められない枠があれば `SEARCH_FAILED` を返します。

- [貪欲法が失敗する例](fixtures/greedy_trap.json)では貪欲法が早番にAを選び、遅番を埋められません。総当たり法は早番にB、遅番にAを割り当て、目的値0を得ます。
- [全員勤務不能の例](fixtures/all_unavailable.json)では総当たり法が唯一の候補である空の割当を検査し、`INFEASIBLE` を返します。貪欲法は `SEARCH_FAILED` を返します。

## O3を試す

O3はCPUでGoogle OR-Tools 9.15.6755を使います。[固定入力](fixtures/tiny.json)を求解し、状態、割当、整数目的値、下界、経過秒、設定、停止理由をJSONで出力します。

```bash
cd 261205
PYTHONPATH=src "$o3_python" -B -m shift.solve fixtures/tiny.json --solver cp-sat
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  "$o3_python" -m pytest -q -p no:cacheprovider tests/test_cp_sat.py
```

[O3の再現手順と結果の読み方](docs/cp-sat.md)に、`o3_python` の準備、整数範囲、期限の扱いを示します。

## O4を試す

O4は総当たり、貪欲、CP-SATの結果を同じ独立検査器で確認し、割当と整数の目的値を出力します。合成入力の比較と勤務不能枠を追加した再求解は、次のコマンドで同じ条件から実行できます。`o3_python` は[専用venvの手順](docs/cp-sat.md#wslでの再現)で準備します。

```bash
cd 261205
o4_results=$(mktemp -d /tmp/optimization-o4-results.XXXXXXXX)
PYTHONPATH=src "$o3_python" -B -m shift.solve --benchmark "$o4_results/benchmark.json"
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  "$o3_python" -m pytest -q -p no:cacheprovider
```

結果の状態、計測区間、比較表、再求解の差分を [O4の検証結果](docs/o4-results.md) にまとめています。
