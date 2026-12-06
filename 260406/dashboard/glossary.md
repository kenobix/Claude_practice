# 開発管理ダッシュボードの用語集

共通語は[データベース・SQL](../../docs/engineering/glossary.md#database)と[フロントエンド・Web](../../docs/engineering/glossary.md#web)を参照してください。

| 用語 | かんたんな説明と、このダッシュボードでの用途 |
| --- | --- |
| ORM（Object-Relational Mapping、オブジェクト関係マッピング） | プログラムの型やオブジェクトと、DBの表や列を対応させる仕組みです。ここではDrizzleでSQLiteの表を定義します。[表定義](backend/src/db/schema.ts) |
| マイグレーション（database migration） | 保存済みデータのあるDBを、新しい表や列の構成へ移行する変更です。このアプリでは既存のタスク表にラベル列を追加する変更があります。[ラベル列の追加](backend/drizzle/0001_add_label_to_tasks.sql) |
| 作業時間ログ（time log）と集計の期間境界 | 計測した作業を記録する行と、日次・週次レポートの範囲を決める境目です。同じ時刻でもタイムゾーンによって日付が変わるため、期間境界の条件も試します。[レポート実装](backend/src/routes/reports.ts)・[回帰試験](backend/tests/reports-and-search.test.ts) |
| 絞り込み（filter）と検索語（search query） | 絞り込みは条件に合う行だけを残します。タスク一覧ではテキスト検索とタグなどの条件を同時に指定した場合も試します。[タスクAPI](backend/src/routes/tasks.ts)・[回帰試験](backend/tests/reports-and-search.test.ts) |
