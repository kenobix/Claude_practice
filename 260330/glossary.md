# Claude Questの用語集

共通語は[ソフトウェア設計・開発](../docs/engineering/glossary.md#software)を参照してください。

| 用語 | このゲームでの意味 |
| --- | --- |
| プレイヤー状態（player state） | 現在地や所持品など、操作に応じて変わる情報です。物語の場所やアイテムの説明とは別に `PlayerState` が持ちます。[状態の実装](claude_quest/state.py) |
| ゲームループ（game loop） | ゲームが進行中に、入力を読み、処理し、結果を表示する繰り返しです。このゲームでは入力待ちを挟んでコマンドごとに進みます。[ゲームの実装](claude_quest/game.py) |
| コンテンツ定義（content definition） | マップやアイテムなど、ゲームで使う内容の記述です。場所の説明と、移動やアイテム使用を実行する処理を別ファイルで管理します。[コンテンツ](claude_quest/content.py) |
