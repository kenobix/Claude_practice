# System Verification Labの用語集

[形式検証の共通用語](../../docs/engineering/glossary.md#verification)と[永続KVの用語](../../261118/kv-engine/docs/glossary.md)を参照してください。

| 用語 | Labでの意味 |
| --- | --- |
| 状態モデルと探索範囲（state model / model bounds） | ファイルの内容、同期済み範囲、索引、成功応答を別々の状態として表し、各操作に対応する遷移を検査します。固定範囲はOpen済みの単一writer、1キー、PUT・DELETE合計3件まで、停止1回までです。[モデルの設計](design.md)・[TLA+モデル](../spec/Durability.tla) |
| 接頭辞（prefix）と応答済みの操作 | 接頭辞は履歴の先頭から連続する範囲です。正常に復旧できた場合、親が成功を観測した操作列を復旧したログが順序どおりに含むことを調べます。未応答の操作が残る場合もあります。[停止位置別の期待値](mapping.md) |
| 空虚な成立（vacuous satisfaction） | 前提になる状態が一度も起きず、条件付きの性質が成立して見えることです。たとえば成功応答を出す経路がなければ「応答済みの操作を失わない」は問題を検出できません。Labは応答や復旧結果へ到達する例も検査します。[有限探索と空虚な成立](../../docs/engineering/formal-verification.md#有限モデルの探索と空虚な成立の確認)・[到達例](../spec/Examples.tla) |
| 早期応答（early acknowledgment）と反例からの回帰 | 書き込みより前に成功と伝える変異を作ると、応答の直後に停止してもログに操作がありません。Labはこの反例を固定DBの子プロセス試験にも対応付けます。[対応表](mapping.md)・[回帰試験](../regression/early_ack_linux_test.go) |
