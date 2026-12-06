# MiniLM Labの用語集

[機械学習の共通用語](../../docs/engineering/glossary.md#ml)と[言語モデルの共通用語](../../docs/engineering/glossary.md#search)も参照してください。

| 用語 | かんたんな説明と、このLabでの用途 |
| --- | --- |
| コーパス（corpus）と来歴記録（manifest） | コーパスは学習や評価に使う文書のまとまりです。来歴記録は文書ID、利用範囲、ハッシュ、分割先などを対応付けます。重複に近い文書は同じグループにまとめてから分割します。[データの仕様](../README.md) |
| Byte BPE（Byte Pair Encoding） | バイト列を出発点とし、頻度の高い隣接ペアを順に一つの単位にまとめる方式です。LabではTokenizerの学習入力をtrainに限り、頻度が同じペアの選び方も固定します。[Tokenizer実装](../src/minilm/tokenizer.py) |
| デコーダーのみのモデル（decoder-only model）と因果マスク（causal mask） | 先頭から順に次のトークンを予測する構成です。因果マスクでは対象位置より後ろの情報を見えなくし、次トークンの答えが入力の将来位置から伝わらないようにします。[モデル](../src/minilm/model.py)・[検証](../tests/test_model.py) |
| パープレキシティ（perplexity、PPL） | 次トークン予測の平均負の対数尤度を指数に戻した値です。値が小さいほど、同じデータ・Tokenizerの条件で正解に高い確率を割り当てています。[評価](l3_evaluation.md) |
| prefill、decode、logits | prefillは入力トークン列の初回処理、decodeは生成を1ステップ進める処理です。logitsは確率に変換する前の候補ごとのスコアで、Labではキャッシュの有無で有効位置のlogitsを照合します。[CPU生成の仕様](l4_inference.md) |
| Greedy生成とBOS・EOS | Greedy生成は各ステップで最高スコアの候補を選びます。BOS（Beginning of Sequence）は開始を、EOS（End of Sequence）は終了を示す予約トークンです。Labは同点なら小さいIDを選び、終了理由も返します。[生成の試験](../tests/test_generate.py) |
