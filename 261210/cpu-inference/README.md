# CPU推論ランタイム

[初学者向け用語集](glossary.md)

固定shapeの合成MLPを、Python標準ライブラリだけで実行します。LinearとReLUは依存順に実行します。返却に指定していない中間値の領域は、最後の読み取り直後に破棄するか再利用に回します。float32重みと、出力チャネルごとのint8重みを同じグラフで比較できます。 [仕様と合格条件](spec.md)・[試験・測定と再現手順](results.md)・[実装演習](../../docs/katas/cpu-inference/README.md)

## 実行例

リポジトリのルートからBashで実行します。Python 3.12で検証しました。入出力幅が2のLinearにReLUをつなぎ、両方の出力を表示します。宣言はReLU、Linearの順で、実行は依存関係に従ってLinearから始まります。

```bash
cd 261210/cpu-inference
python3 -B - <<'PY'
from runtime import Linear, Relu, Weights, compile_graph, quantize

weights = Weights.from_floats(2, 2, [2., -1., 1., 1.])
for parameters in (weights, quantize(weights)):
    nodes = [Relu("a", "h"), Linear.from_floats("h", "x", parameters, [1., -1.])]
    plan = compile_graph(2, 2, nodes, ["a", "h"])
    print(plan.run([1., 3., -2., 1.]))
PY
```

1行目はfloat32重み、2行目はint8から復元した重みを使った結果です。`a` はReLU、`h` はLinearの出力です。

```text
{'a': (0.0, 3.0, 0.0, 0.0), 'h': (0.0, 3.0, -4.0, -2.0)}
{'a': (0.0, 3.0, 0.0, 0.0), 'h': (-0.02362203598022461, 3.0, -4.007874011993408, -2.0)}
```

量子化すると、1出力チャネル目の重み `[2, -1]` はscale `FP32(2/127)` を使って `[127, -64]` になります。この例ではLinearの出力に差があり、ReLUの出力は両方とも一致します。 [丸めの仕様](spec.md#重み量子化)・[順位が逆転する例と性能](results.md#i3i4の性能計測)

## コードリーディング

1. `compile_graph` から `_graph_order` と `_output_widths` を読みます。各辺が入力へつながるかを検査し、shapeと容量を実行前に決めます。 [ランタイム](runtime.py)
2. `_plan_buffers` が記録する最後の利用位置を確認します。 `x → h → a → early` と `h → late` では、 `a` の計算後も `h` を保持します。 `Plan._run` はこの計画に従って読み書きし、指定出力をコピーして返します。 [分岐の試験](tests/test_buffers.py)
3. `quantize` と `QuantizedWeights._values` を読み、1行分のscaleと復元値を手計算例に当てはめます。僅差の順位変動は独立した2クラス例で確認できます。 [量子化の試験](tests/test_quantization.py)

Python版は固定shape、単一入力、複数の指定出力に対応します。複数入力を合流させる演算、モデルファイルの読み込み、整数積和、学習済みMLPやTransformerの品質は検証範囲外です。 [テンソル自動微分](../../261206/README.md#テンソル自動微分)・[品質監査](../../docs/phase4-quality-audit.md#cpu推論)
