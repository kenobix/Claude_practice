# CPU推論ランタイム

固定shapeの合成MLPを、Python標準ライブラリだけで実行します。LinearとReLUの依存順を先に決め、中間値を最後に読む演算の直後に、その領域を解放します。float32重みと、出力チャネルごとのint8重みを同じグラフで比較できます。 [I0の仕様と合格条件](spec.md)・[試験・測定と再現手順](results.md)

## 実行例

リポジトリのルートから `cd 261210/cpu-inference` で移動します。次の例では、入出力幅が2のLinearにReLUをつなぎます。依存関係から実行順を決めるため、宣言を逆順にしても動きます。

```python
from runtime import Linear, Relu, Weights, compile_graph, quantize

weights = Weights.from_floats(2, 2, [2., -1., 1., 1.])
for parameters in (weights, quantize(weights)):
    nodes = [Relu("a", "h"), Linear.from_floats("h", "x", parameters, [1., -1.])]
    plan = compile_graph(2, 2, nodes, ["a"])
    print(plan.run([1., 3., -2., 1.]))
    print(plan.stats)
```

float32のLinearでは、入力の1行目 `[1, 3]` から `[2×1−3+1, 1+3−1] = [0, 3]` を得ます。2行目のLinear出力は `[-4, -2]`。ReLUを通した平坦な結果は `(0.0, 3.0, 0.0, 0.0)` です。重みを量子化した経路では、1出力チャネル目のscaleはfloat32に丸めた `2/127`。重み `[2, -1]` を `[127, -64]` に変換し、復元した重みで同じ積和を計算します。

## コードリーディング

1. `compile_graph` から `_graph_order` と `_output_widths` を読みます。各辺が入力へつながるかを検査し、shapeと容量を実行前に決めます。 [ランタイム](runtime.py)
2. `_plan_buffers` が記録する最後の利用位置を確認します。 `x → h → a → early` と `h → late` では、 `a` の計算後も `h` を保持します。 `Plan._run` はこの計画に従って読み書きし、指定出力をコピーして返します。 [分岐の試験](tests/test_buffers.py)
3. `quantize` と `QuantizedWeights._values` を読み、1行分のscaleと復元値を手計算例に当てはめます。僅差の順位変動は独立した2クラス例で確認できます。 [量子化の試験](tests/test_quantization.py)・[実装演習](../../docs/katas/cpu-inference/README.md)

Python版は固定shape、単一入力、複数の指定出力に対応します。複数入力を合流させる演算、モデルファイルの読み込み、整数積和、学習済みMLPやTransformerの品質は今回の検証範囲外です。学習と勾配は別のLabで扱っています。 [テンソル自動微分](../../261206/README.md#テンソル自動微分)
