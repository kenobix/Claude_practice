# O3のCP-SAT求解器

勤務可能な従業員・日・シフトの組にブール変数を作ります。各勤務枠の変数の和を必要人数と一致させ、従業員ごとに同じ日の割当を1枠まで、期間内の勤務分の合計を上限までに制約します。希望休に勤務した際の違反重みを整数で足し、最小化します。

## 整数範囲と終了状態

OR-Tools 9.15のモデル検証は、変数の値域から算出した整数式の最大活動値を `(2^63 - 1) // 2` 以下に制限します。勤務分の上限が式の最大値以上なら、その制約を省けます。勤務可能人数を超える需要が1枠でもあれば、矛盾だけを含むモデルで実行不能を判定します。モデルに残る勤務時間制約や目的式の最大値がCP-SATの範囲を超えた場合は `MODEL_INVALID` と `cp_sat_integer_range` を返します。入力仕様に違反するJSONは、OR-Toolsの読み込み前に拒否します。

結果が `OPTIMAL` または `FEASIBLE` の場合は、元JSONと割当をO0の独立検査器に渡します。検査器の目的値とモデルの整数式を評価した値も照合します。制約違反や目的値の不一致があった場合、割当を破棄して `MODEL_INVALID` を返します。同じ目的値の最適解は複数あり得ます。

| 状態 | CP-SAT求解器の戻り値 |
| --- | --- |
| `OPTIMAL` | 検査済みの割当と整数目的値。証明済みの最適値を下界にも使う。 |
| `FEASIBLE` | 検査済みの割当と整数目的値。下界は `null`。 |
| `INFEASIBLE` | 求解器が実行不能を証明。割当、目的値、下界は `null`。 |
| `UNKNOWN` | 求解器で未確定、または子プロセスの外部期限。割当、目的値、下界は `null`。 |
| `MODEL_INVALID` | 整数範囲、モデルの検証、求解器、独立検査のいずれかで異常を検出。割当、目的値、下界は `null`。 |

OR-Toolsが公開する目的値と下界は倍精度浮動小数点数です。目的値は元JSONから整数で再計算します。CP-SAT求解器は丸めの影響を受ける下界を渡しません。O4のCLIは検査済みの実行可能解に対して、元JSONから整数の緩和下界とgapを求めます。求解器の絶対・相対gapの早期終了を両方とも無効にします。 [モデル検証の実装](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model_checker.cc)・[結果型の定義](https://github.com/google/or-tools/blob/v9.15/ortools/sat/cp_model.proto)・[gap終了の実装](https://github.com/google/or-tools/blob/v9.15/ortools/sat/synchronization.cc)・[O4の結果と下界](o4-results.md#終了状態と下界)

## 時間制限

CLIの入力ファイル読み込み後から、子プロセスで行うJSON検証、モデル構築、求解、独立検査と親での結果受信までを計測します。既定は30秒で、`--time-limit-seconds` に0〜30秒を指定できます。求解器はseed 1、1 workerで実行します。モデル検証後に残った時間の90%を求解器に渡し、残りを結果の検査と受信に使います。親は外部期限に達した子プロセスを停止・回収し、期限後に届いた結果も `UNKNOWN` にします。プロセスの生成・回収と親でのシリアル化にかかる時間は、OSの状態や入力サイズによって期限を超えることがあります。

## WSLでの再現

Python 3.12、Linux x86_64、glibc 2.27以上が対象です。OR-Toolsと推移依存を [requirements-cp-sat.lock](../requirements-cp-sat.lock) に固定しています。G1で検証したPython 3.12.3とpytest 9.2.0を使い、O3用のvenvを一時領域に作ります。MiniLMのvenvは変更しません。 [Googleの導入手順](https://developers.google.com/optimization/install/python)・[OR-ToolsのPyPI配布](https://pypi.org/project/ortools/9.15.6755/)

`261204` で実行します。ネットワーク利用を承認済みの通常WSL端末で、ハッシュに一致するwheelを公式PyPIから取得します。すでに取得したwheelがある場合は、そのwheelhouseからオフラインでインストールできます。

```bash
o3_env=$(mktemp -d /tmp/optimization-o3-env.XXXXXXXX)
python3.12 -m venv "$o3_env/venv"
o3_python="$o3_env/venv/bin/python"

"$o3_python" -m pip --isolated download --no-cache-dir \
  --index-url https://pypi.org/simple --only-binary=:all: --require-hashes \
  --dest "$o3_env/wheels" -r requirements-cp-sat.lock
"$o3_python" -m pip --isolated install --no-cache-dir --no-index \
  --find-links "$o3_env/wheels" --only-binary=:all: --require-hashes \
  -r requirements-cp-sat.lock
"$o3_python" -m pip check
"$o3_python" -c 'import ortools; print(ortools.__version__)'
```

同じvenvで試験する場合は、G1で保存したwheelhouseからpytestとその依存だけを追加します。

```bash
o3_g1="$HOME/.local/share/claude-practice/g1/261202"
rg '^(iniconfig|packaging|pluggy|pygments|pytest)==' \
  "$o3_g1/lock/requirements.lock" > "$o3_env/pytest.lock"
"$o3_python" -m pip --isolated install --no-cache-dir --no-index \
  --find-links "$o3_g1/wheelhouse" --only-binary=:all: --require-hashes \
  -r "$o3_env/pytest.lock"
PYTHONPATH=src "$o3_python" -B -m shift.solve fixtures/tiny.json --solver cp-sat
PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 \
  "$o3_python" -m pytest -q -p no:cacheprovider tests/test_cp_sat.py
```
