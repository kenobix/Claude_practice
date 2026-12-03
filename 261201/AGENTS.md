# System Verification Labの作業指示

- [承認済み計画](../261130/plan_system_verification.md)と[受入記録](docs/acceptance.md)を照合し、最初の未完工程から再開します。
- 標準サンドボックスのシェルで `261201/` と専用一時領域だけに書き込みます。初回と書込み境界の変更時は[G1の手順](../261130/g1_environment_runbook.md#実運用と後続工程)で模擬ファイルを使って確認します。
- 固定DBの試験と変異は専用checkoutで実行します。パッチツール、他のworktreeへのアクセス、無断の導入・送信・支出を禁止します。
- G1のJDK、TLA+ Tools、Goを再利用します。TLCはJVMヒープ4 GiB、2 workers、1回10分を上限とし、WSLのメモリ不足やSwapの継続増加時は負荷を下げます。
- 共有Git参照の更新、ステージ、commit、push、PR操作は統合担当に引き継ぎます。
