# CPU推論ランタイムの用語集

[量子化の共通定義](../../docs/engineering/glossary.md#ml)と[shape・浮動小数点](../../docs/engineering/glossary.md#numerical)も参照してください。

| 用語 | かんたんな説明と、このランタイムでの意味 |
| --- | --- |
| 依存グラフと実行順（dependency graph / execution order） | 演算がどの値を読むかを矢印で示し、入力を作る演算から先に実行します。宣言の並びが依存順でなくても、コンパイル時に実行順を決めます。[グラフの仕様](spec.md) |
| LinearとReLU（Rectified Linear Unit） | Linearは各入力に重みを掛けて足し、バイアスを加える層です。ReLUは `max(0, x)` を計算して負の値を0にします。固定shapeの合成MLPはこれらの演算を組み合わせます。[演算の実装](runtime.py) |
| 活性バッファー（activation buffer）と最終利用（last use） | 活性は層の途中で作られる値です。最後の読み取りが終わった領域を、同じ実行中に要素数の等しい値へ再利用します。最終出力として返す値は返却まで保持します。[バッファーの試験](tests/test_buffers.py) |
| 出力チャネルごとの対称int8量子化 | Linearの出力ごとに重みの倍率 `s` を持ち、整数を `-127` から `127` に収めます。実行時は重みを浮動小数点へ復元し、Linearの浮動小数点カーネルに渡します。格納サイズと実行時間は別の測定です。[量子化仕様](spec.md)・[量子化試験](tests/test_quantization.py) |
| Top-1と近接したスコア | Top-1は最大スコアの出力です。量子化前後で上位のスコアが近いと順位が入れ替わることがあり、固定入力の一致試験とは別に近接例を調べます。[数値と性能の結果](results.md) |
