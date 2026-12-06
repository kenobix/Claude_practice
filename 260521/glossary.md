# 静的チャットアプリの用語集

OpenAI版とGemini版の用語です。[Webの共通用語](../docs/engineering/glossary.md#web)と[APIキーの説明](../docs/engineering/glossary.md#network)も参照してください。

| 用語 | チャットアプリでの意味 |
| --- | --- |
| ブラウザーからの直接呼び出し | JavaScriptが、利用者の入力したAPIキーを使い、対応する提供元のAPIへリクエストを送ります。GitHub Pagesは静的ファイルの配信を担当します。[OpenAI版](index.html)・[Gemini版](gemini.html) |
| `localStorage` と設定 | 入力したキーとモデルの設定を同じオリジンのブラウザー内に保存します。提供元へのリクエストにはキーを使うため、設定を保存する場所と通信相手は別の確認項目です。[OpenAI版とGemini版の構成](README.md) |
| 会話履歴（conversation history） | 送信済みの入力と返答を含むメッセージの並びです。画面の会話履歴を使って後続のメッセージを送る処理と、キーやモデル設定を保存する処理が分かれています。[OpenAI版](index.html)・[Gemini版](gemini.html) |
