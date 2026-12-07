# 公開プロジェクトカタログの更新

[公開カタログ](project-catalog.json)に、公開できるプロジェクトの概要、実装・資料の場所、GitHub Pagesの公開先を記録します。ルートREADMEの一覧を生成する元データです。GitHub Pagesトップとポートフォリオでも、同じJSONを参照できます。

## 更新手順

1. 実装と公式の受入記録を照合し、該当するプロジェクトを更新します。検証の条件や限界は `validation` に書き、`evidence` から根拠の資料へリンクします。
2. 公開ページを追加するときは、配信先の内容とページ内リンクを確認して `pages` を更新します。
3. ルートで以下のコマンドを実行し、READMEとJSONの差分を確認します。生成範囲はREADMEのHTMLコメントで示しています。

```sh
python3 docs/tools/sync_project_readme.py
python3 docs/tools/sync_project_readme.py --check
```

`--check` はREADMEを書き換えずに生成結果と照合します。Pythonの標準ライブラリを使います。公開先の応答とリンク先の見出しは、別途ブラウザかHTTPクライアントで確認してください。

## 項目

- `projects` と `pages` のキーは安定したIDです。 `pages.*.project` に対応するプロジェクトIDを指定できます。 `featured` を付けたプロジェクトは主要一覧に掲載します。この一覧から直接案内する公開ページには `featured_label` を付けます。
- プロジェクトの `name` と `summary` は日英の組です。 `date` は日付ディレクトリのIDです。状態は `statuses` のキーで指定します。`learning` 分野はREADMEの折りたたみ欄に掲載します。
- `implementation` と `documentation` はリポジトリルートからの相対パスです。 `evidence` には同じ形式か、公開された受入PRなどのHTTPS URLを使います。
- `pages.*.path` と `pages.*.links[].path` は `pages_base_url` からの相対パスです。ブラウザで動くアプリ、動画や資料、ローカルで動かすための解説は、リンク先で利用できる内容に応じて記述します。
- `reviewed_main_sha` はカタログ全体を棚卸しした基準mainの完全SHAです。全体を再確認したときに更新します。各検証の対象版と条件はリンク先の記録で確認してください。
- 契約情報、資格試験、個人的な目的、非公開ログはカタログの対象外です。環境構築や運用の過去ログはリンクをルートREADMEの折りたたみ欄で管理します。
