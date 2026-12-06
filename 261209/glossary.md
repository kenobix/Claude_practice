# 検索エンジンの用語集

[転置索引、BM25、Top-kの共通定義](../docs/engineering/glossary.md#search)を参照してください。

| 用語 | この検索エンジンでの意味 |
| --- | --- |
| 語の切り出し（tokenization） | 大文字と小文字の違いを `casefold()` でそろえ、空白で語を分けます。句読点は語の一部です。ここでの語は、言語モデルのトークンIDとは用途が異なります。[索引実装](search_engine/index.py) |
| 語の頻度と文書頻度（TF / DF） | TF（Term Frequency）は一つの文書に同じ語が出る回数、DF（Document Frequency）はその語が現れる文書数です。ある語が文書aに2回、文書bに1回ならDFは2です。[固定文書](fixtures/corpus.jsonl) |
| IDF（Inverse Document Frequency、逆文書頻度） | 多くの文書に出る語の寄与を小さくする重みです。MVPでは `N` を全文書数、`df` をその語の文書頻度とし、`ln(1 + (N - df + 0.5) / (df + 0.5))` を使います。空文書も `N` に含めます。[採点式と手計算](README.md) |
| 同点規則（tie-breaking）と候補の範囲 | いずれかのクエリ語が一致する文書を採点し、正の有限スコアを降順に、同点なら文書IDの昇順に並べます。上位の境界で同点になってもこの順序に従います。[順位の試験](tests/test_search.py) |
