# リアルタイム共同編集の用語集

[WebSocketとIndexedDB](../../docs/engineering/glossary.md#web)、[認証と認可](../../docs/engineering/glossary.md#network)も参照してください。

| 用語 | かんたんな説明と、このアプリでの意味 |
| --- | --- |
| CRDT（Conflict-free Replicated Data Type）とYjs | 複数の端末で行った更新を統合するデータ構造です。同じ更新がすべて届けば、各端末の状態が一致するように設計します。このアプリはYjsの `Y.Text` に本文を持ち、サーバーは受信更新を正式な文書に反映する前にコピーで検査します。[文書設計](design.md) |
| state vectorと差分更新 | state vectorは各クライアントの挿入の進み具合を要約し、不足する更新を求める手掛かりです。ベクトルが同じでも削除差分があり得るため、再接続時に一致だけで完了と判定しません。[再接続の仕様](phase2-storage.md) |
| `APPLIED` と `ACK` | `APPLIED` は状態を変えた更新を購読者へ配信する通知です。`ACK`（acknowledgment）はコミット後に送信元へ返す保存確認です。状態を変えない新規操作にも受理記録を残して `ACK` を返します。対応する `ACK` を受けると端末の送信待ちから消します。[保存と再送](phase2-storage.md) |
| Awareness（編集中の表示情報） | 接続している利用者やカーソルの位置を示します。本文のようにSQLiteへ保存せず、接続中の表示に使います。[通信メッセージ](phase1-protocol.md) |
| `grant_revision`（付与版） | 利用者の文書権限を識別する版です。権限が失効して再付与されても版が進み、旧版の未送信編集は現在の本文への同期から隔離されます。[認可仕様](phase3-access.md)・[ブラウザー試験](../app/tests/phase3.spec.ts) |
