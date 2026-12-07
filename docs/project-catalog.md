# 公開プロジェクトカタログの更新

[公開カタログ](project-catalog.json)に、公開できるプロジェクトの概要、実装・資料の場所、GitHub Pagesの公開先を記録します。ルートREADMEの一覧を生成し、GitHub Pagesトップと技術ポートフォリオも同じJSONを読みます。

## 更新手順

1. 実装と公式の受入記録を照合し、該当するプロジェクトを更新します。検証の条件や限界は `validation` に書き、`evidence` から根拠の資料へリンクします。
2. 公開ページを追加するときは、配信先の内容とページ内リンクを確認して `pages` を更新します。
3. ルートで以下のコマンドを実行し、READMEとJSONの差分を確認します。生成範囲はREADMEのHTMLコメントで示しています。

```sh
python3 docs/tools/sync_project_readme.py
python3 docs/tools/sync_project_readme.py --check
```

`Project catalog` はPRとmainへのpushで `--check` を実行します。Pythonの標準ライブラリでJSONの重複キー、必須項目、日英の文言、内部リンクのパス、Pagesの配信元ファイル、READMEの生成結果を照合します。分類と状態の英語ラベルや、ポートフォリオの事例・開発履歴が参照するプロジェクトIDは `node 261207/pages-portfolio/check_catalog.mjs` で照合します。

リポジトリのルートにある6桁の日付ディレクトリは、プロジェクトの `date` またはREADMEの手書き部分にある有効なリンクで案内します。公開カタログの対象外となる環境構築や運用の記録は後者に記載します。カタログのリンクに空白や括弧、山括弧を含める場合はパーセントエンコードします。

Pagesの配信元は静的ファイル、ディレクトリの `index.html`・`index.md`・`README.md`、または `.html` に対応するMarkdownを確認します。CIの判定はローカルで完結します。実際の配信、アンカー、日英の表示や操作は、公開後に [ブラウザ試験とHTTPリンク検査](../261207/pages-portfolio/README.md#試験の再現)で確認します。

## 項目

- `projects` と `pages` のキーは安定したIDです。 `pages.*.project` に対応するプロジェクトIDを指定できます。 `featured` を付けたプロジェクトは主要一覧に掲載します。この一覧から直接案内する公開ページには `featured_label` を付けます。
- プロジェクトの `name` と `summary` は日英の組です。`validation` がある場合は `validation_en` も書きます。`date` は日付ディレクトリのIDです。状態は `statuses` のキーで指定します。`learning` 分野はREADMEの折りたたみ欄に掲載します。
- `implementation` と `documentation` はリポジトリルートからの相対パスです。 `evidence` には同じ形式か、公開された受入PRなどのHTTPS URLを使います。
- `pages.*.path` と `pages.*.links[].path` は `pages_base_url` からの相対パスです。動くアプリ、動画や資料、手元での実行手順を区別して、リンク先でできることを `description` と `description_en` に書きます。見出しと関連リンク名は `title` と `title_en` に書きます。
- `reviewed_main_sha` はカタログ全体を棚卸しした基準mainの完全SHAです。`reviewed_main_date` はそのコミットのJST日付です。全体を再確認したときに両方を更新します。各検証の対象版と条件はリンク先の記録で確認してください。
- 契約情報、資格試験、個人的な目的、非公開ログはカタログの対象外です。環境構築や運用の過去ログはリンクをルートREADMEの折りたたみ欄で管理します。

## 集計

サイトはプロジェクトIDごとに1件を主分野1つに数えます。`learning` 分野は保留中の案件を含めて別枠に表示します。公開デモ・資料の件数は `pages` のIDで数え、`entry` と付随リンクを除きます。棚卸しの基準は日付とSHAで表示します。

## サイト表示の更新

通常のプロジェクト追加ではカタログを更新し、READMEを再生成します。代表事例の設計、処理フロー、実測値と出典を変える場合は [cases.mjs](../assets/portfolio/cases.mjs) を更新します。分類や共通文言の英訳を追加する場合は [labels.mjs](../assets/portfolio/labels.mjs) を更新します。既存の分類と技術を使うプロジェクトでは表示コードの更新は不要です。[デザイン方針と再現手順](../261207/pages-portfolio/README.md)
