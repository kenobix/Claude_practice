# CI Runnerの用語集

[CI/CDの共通用語](../../../docs/engineering/glossary.md#operations)と[Webhookや認証の説明](../../../docs/engineering/glossary.md#network)も参照してください。

| 用語 | CI Runnerでの意味 |
| --- | --- |
| runとattempt | runは受け付けた仕事、attemptはそれを実行する個々の試行です。基盤障害から再試行するときはrun IDと受理SHAを引き継ぎ、新しいattemptを作ります。[実行と再試行の設計](design.md) |
| claim、lease、heartbeat | claimでワーカーが仕事を取得し、期限付きの実行権（lease）を得ます。ワーカーは稼働中にheartbeatを送り、leaseを更新します。失効したattemptをどう終了・回収するかは別の処理で判定します。[実行権の設計](worker-claim.md)・[期限監視](../src/ci_runner/expiry_monitor.py) |
| 受理commitと固定fixture | 受理したコミットのSHAと、実行を許した既知の試験用ファイルを照合します。検証済みの固定fixtureを使ってコンテナをビルドし、由来を結果に記録します。[ソースの照合](commit-source-readiness.md)・[一件実行の仕様](fixture-worker.md) |
| コンテナ作成台帳と回収確認 | 作成を要求する前に予約を残し、把握したコンテナの完全IDを使って回収を確認します。台帳に予約がありIDを確認できなければ、一覧が空でも結果不明として再試行を保留します。[コンテナ作成と失効後の回収](design.md)・[回帰試験](../tests/test_orphan_cleanup.py) |
| 結果確定（finalization） | 結果、正式attemptへの参照、上限付きログなどをDBに保存する工程です。コンテナ内のコマンド終了と、保存済み結果を利用できる状態を区別します。[結果確定の仕様](result-finalization.md) |
