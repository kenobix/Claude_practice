# 外部候補の一次評価

公開された一次資料とGitHubの既定ブランチのコミットを2026-12-05に確認した。表のリンクが調査時の固定SHAを示す。実行用の固定版は、採用判断の前にパッケージ・配布物の版、ハッシュ、依存、対象ライセンスまで固定する。

この段階の通信先は一次資料の閲覧先。表に示す導入・実行時の接続先は文書で確認できたサービスと、導入経路から想定されるレジストリを記載した。実効権限、外向き通信、テレメトリ、初回ダウンロードは実機未検証。採用前に、公開fixtureのみを入れた専用環境、外向き通信の許可リスト、必要最小権限、既存ログ・資格情報を参照できないこと、無効化・復元手順を確認する。記載の省略だけで通信なしとは判定しない。

## トークン効率

| 候補・ライセンス | Codex対応、導入と接続・権限 | 実測根拠、重複と保守判断 |
| --- | --- | --- |
| [ccusage](https://github.com/ccusage/ccusage/tree/07b7be85dc6c752f3f4cb7317410e7ac6ae4b01b) MIT | Codexの日別・セッション別集計を文書化。npm等から導入し、Codexログの読み取りが必要。照合時は自作の合成ログとオフライン実行に限定。 | 削減ツールではない。現行rolloutの応答・親子・審査・forkが集計と一致する場合のみ照合に使用。現状は標準Pythonの集計で足りる。 |
| [TokenEconomizer](https://github.com/microsoft/TokenEconomizer/tree/7993da53b42288263e2837c96707a2fc30f90066) MIT | Codexプラグイン。GitHubのローカルcloneとHook信頼を要求する手順。セッション解析、設定変更、別モデルによるループ判定があり、モデル接続と追加消費があり得る。 | 複数機構を一括で使うと原因が分からない。共通Skillsと重なる部分が多い。元ログへのアクセスとモデル呼出しの送信先・使用量が明らかになるまで保留。 |
| [RTK](https://github.com/rtk-ai/rtk/tree/c089965bb45fab320403b5f560969d92b22b4f65) Apache-2.0 | Codex用Hook手順あり。試すなら固定した単体バイナリを明示呼出しし、GitHubの配布元を確認。子コマンドと出力を読めるため、許可コマンドを限定。 | 公称値は主に開発コマンドの出力削減。既存の出力制限と比較し、終了コードと重大エラー原文が別経路で保存できる場合だけ試す。 |
| [Serena](https://github.com/oraios/serena/tree/ea2578fd3a9e4c6e4ecd6ecabca5b303a5621950) 本体GPL-3.0-or-later、SolidLSP MIT | CodexからローカルMCP。Python依存と言語サーバーの配布先、ワークスペース探索・編集・ローカルUIの権限が必要。候補は読み取りツールに制限できる構成。 | シンボル探索は大きなコードで候補。既存の `rg` と比較。言語ごとの索引・依存管理が必要で、現行Pythonの小規模課題は後回し。 |
| [ast-grep](https://github.com/ast-grep/ast-grep/tree/6af5cdc473fa838039a23a4b43819eaa9a610074) MIT | Codexから通常CLIとして使用可。GitHubまたはパッケージ配布元から導入。検索はローカルファイル読み取り。rewriteの権限は別扱い。 | 構文検索の候補。単純検索は `rg` で十分。構文を使う明確な課題でのみ検討。総トークンの実測なし。 |
| [context-mode](https://github.com/mksglu/context-mode/tree/d4da3c7d7b8349c3ccbf08e163e6e280278954f5) Elastic License 2.0 | Codexプラグイン／ローカルMCP。npm・GitHubが導入先。ツール出力をローカルDBに索引化し、コード実行機能も持つ。 | 公開ベンチは文脈に入るバイト数。原文の保存、DBの保護と消去、実行隔離、既存の圧縮・出力制限との重複の確認コストが高い。初回から外す。 |
| [bm629/agent-skills](https://github.com/bm629/agent-skills/tree/7f3a7ecc18621deac40b5c366bcceeb84089d912) MIT | Codex向けSkill。GitHub／skills CLI経由。各Skillのスクリプトと要求権限は個別。 | token-optimizationの観点は自前のB1と重なる。全体導入の根拠がなく、該当手順の照合に留める。 |
| [codex-token-discipline](https://github.com/Yice-AI/codex-token-discipline/tree/451325e5767477022d6b0c2ef6ed8d6caf60b8f5) MIT | 個別Skill対応。まとめて導入するとGitHub配布コードがグローバルAGENTSやMCP、ローカルコマンドを書き換え、RTK・Serenaを導入し得る。報告はセッションログを読む。 | RTK推計と履歴を扱う。設定の重複と複合要因が大きいため、まとめて導入する候補から外す。 |

## 次に比較する候補

[公開予備比較](resume-ab.md#公開課題の予備比較)では、実装担当の非キャッシュ入力が減る一方で出力は増え、共通親の消費も大きかった。次の候補では、追加導入が要らないB2を優先する。systematic-debuggingを参考に、仮説と反証を先に固定する手順だけを比較し、親の調査と再試行も測る。次はB3で、任意の専門エージェントを起動する条件を比較する。必須の独立レビューは両条件で維持する。

外部ツールは、既存の出力制限を使っても定型出力が消費の主因ならRTK、`rg`で足りないシンボル探索が主因ならSerenaを個別に検討する。TokenEconomizerは、ログ読み取りと補助モデルの接続先・使用量を確認でき、個別機能を分けて比較できる場合に検討する。いずれも表の導入条件を照合し、必要な承認を得てから試す。

## 品質向上

| 候補・ライセンス | Codex対応、導入と接続・権限 | 根拠、重複と保守判断 |
| --- | --- | --- |
| [Trail of Bits Skills](https://github.com/trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4) CC-BY-SA-4.0 | CodexからGitHub marketplaceを登録可能。対象Skillに応じて読み取り監査、外部ツール・依存の利用権限が異なる。 | セキュリティレビュー時の専門候補。現在の独立レビューと重なる全体導入は見送る。 |
| [Superpowers](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7) MIT | Codexの公式プラグインカタログから導入可。個別Skillと全体の自動起動範囲を区別し、追加スクリプト・Hookの有無を版ごとに確認。 | systematic-debuggingの原因特定だけをB2の候補にする。設計・レビュー・完了判定全体は既存運用と重複。 |
| [PR Review Toolkit](https://github.com/anthropics/claude-plugins-official/tree/0222014ee4c005916dd3662a736fa3d0409b89ab/plugins/pr-review-toolkit) リポジトリApache-2.0、対象ファイルの条件は導入前に確認 | 提供手順はClaude Code向け。Codexでの同等動作は未確認。GitHubのプラグインと、差分を読むレビュー担当が必要。 | レビュー観点の参考。既存の独立レビュー方式を優先し、移植と二重管理は見送る。 |
| [wshobson/agents](https://github.com/wshobson/agents/tree/e66c24f24d475dff3d34cc3042038b4003ced44e) MIT | Codex対応のmanifestと生成アダプターを文書化。GitHub marketplaceまたは生成経路。各agentが読むデータと呼び出すツールは個別。 | 生成時の検証がある。担当を増やすと入力や子の消費が増えるため、B3は既存サブエージェントから開始。 |
| [OpenAI Plugins](https://github.com/openai/plugins/tree/981b02c0c44058b595f3b4180002c3ae3c806d40) リポジトリ全体のライセンスは未確認 | Codexのmanifest例。対象によりMCP、外部アプリ、Hook、認証の権限が異なる。GitHubと各サービスが候補。 | manifest確認用。今回のCPU集計・CLI製品に必要な個別プラグインは見つかっていない。 |
| [Playwright CLI](https://github.com/microsoft/playwright-cli/tree/bca79d3697a752a0b7fbfaeb09bcff18b9dab0a2) Apache-2.0 | CodexからCLIと対応Skillを利用可能。npm・ブラウザ配布元・試験対象URLが候補。ブラウザデータや画面・トレースにアクセスする。 | UI試験の候補。既存のブラウザ試験方式を上回る効果を対象UIごとに測る。今回の製品にはUIがない。 |
| [NVIDIA Skills](https://github.com/NVIDIA/skills/tree/4c28452d0f686e185de5d2fd0d445ab85308a380) Apache-2.0とCC-BY-4.0を確認、個別条件を照合 | Codex向けSkill／プラグイン。GitHub・各製品の配布サイトと、製品によってMCPやNVIDIAサービス・ハードウェア権限。 | 署名と公開評価がある。CUDA等が必要な案件で該当Skillだけを検討。今回はCPU。 |
| [Hugging Face Skills](https://github.com/huggingface/skills/tree/b76dfd959d2b2efdd4ccd385df702a962b659cf2) Apache-2.0 | Codexで個別Skillを読ませる経路あり。使用する場合はGitHub／Hub／CLI依存、Hubのデータやジョブ操作の権限を個別確認。 | 学習・評価への専門性はある。既存のml-engineeringと重なり、今回の2案件には不要。 |

公開値は各提供元の条件に依存する。このリポジトリの課題、全応答の使用量、同じ受入基準で測った削減値は全候補で未取得。最初の比較は外部ツールなしで行い、効果がある場合にも全体設定への反映は別に判断する。
