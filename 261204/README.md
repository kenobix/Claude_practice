# 261204 Optimization Lab

合成データから、必要人数と勤務条件を満たすシフトを求めます。希望休に勤務を割り当てた場合は違反重みを加え、合計が最小になる割当を探します。対象と工程ごとの受入条件は[既存計画](../261130/plan_optimization_lab.md)に従います。

O0では[入力形式と独立検査器](docs/input-and-checker.md)を実装し、CPUで技術条件を確認しました。O1の求解器実装は、対象コミットを独立レビューし、利用者がO0の正式受入とO1への移行を承認した後に始めます。[作業記録とレビュー項目](work_log.md)

## O0を試す

Python 3.12とpytestを使います。実行時の依存はPython標準ライブラリだけです。G1で確認済みのpytest 9.2.0を使う場合は、リポジトリのルートから次を実行します。

```bash
(
  cd 261204 || exit 1
  PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
    "$HOME/.local/share/claude-practice/g1/261202/venv/bin/python" \
    -m pytest -q -p no:cacheprovider tests/test_checker.py
)
```

[固定入力](fixtures/tiny.json)は2人・1日・1枠で、必要人数は1人です。Aの希望休違反の重みは2、Bは0です。Bを1人割り当てると必須制約を満たし、目的値は0になります。Aを1人割り当てても必須制約を満たしますが、目的値は2です。
