# AI & Software Practice

生成AI・機械学習・ソフトウェア開発の学習記録と成果物を、日付ごとに管理するリポジトリです。

**GitHub Pages:** https://kenobix.github.io/Claude_practice/

---

[第4期開発計画案](docs/phase4-plan.md)・[既存成果とコードリーディング](docs/phase4-inventory.md)・[第4期4製品の品質監査](docs/phase4-quality-audit.md)・[実装演習](docs/katas/README.md)

[初学者向け技術用語集](docs/engineering/glossary.md)・[日付別の確認一覧](docs/engineering/glossary-coverage.md)

## ディレクトリ一覧

| ディレクトリ | 内容 |
|------------|------|
| [260330](260330/README.md) | Pythonでテキストアドベンチャーゲーム（Claude Quest）を作成。Claude Codeによるコード生成の初回実践。 |
| [260331](260331/) | ローカルリポジトリをGitHubにpushするまでの作業記録。PAT認証・メールプライバシー設定・履歴書き換えのエラー対処を含む。 |
| [260401](260401/) | Claude.aiのコネクタ機能（Google Drive・Gmail・Calendar・GitHub・Notion・TickTick・Figma）を設定し動作確認。 |
| [260402](260402/) | RemotionとClaude Codeを使いClaude Code紹介動画（MP4・28秒）を作成。WSL環境でのChrome依存ライブラリ・日本語フォント問題の解決含む。 |
| [260405](260405/) | スマホからClaude Codeを操作する2つの方法（Remote Control・Dispatch）を調査・設定。WSLとWindowsの制約と使い分けを整理。 |
| [260406](260406/dashboard/README.md) | 個人開発管理ダッシュボード（React・Hono・SQLite）。Claude Codeで構築したタスク管理とタイマーに、日次・週次レポート、タスク検索、タグ絞り込みを追加。 |
| [260413](260413/work_log.md) | Anthropic Academyの学習記録。Claude Codeで使う既存のSkills MCPサーバーに、Skill内のファイル一覧とローカル参照の検証を追加。 |
| [260427](260427/) | WSL2上にOpenClaw（AIエージェントフレームワーク）とOllama（ローカルLLM）を構築。qwen2.5モデルの動作確認・パラメータ調整を記録。Gemini 2.5 Flash APIへの移行も実施。 |
| [260502](260502/) | Claude Designを調査・実践。Kenshinデザインシステム（ポートフォリオ・提案デッキ・ワンページャー・紹介アニメーション）をClaude Designハンドオフから実装。 |
| [260510](260510/) | WSL2セキュリティ学習カリキュラム第1回。Linux権限・プロセス分離をブラウザ上のフェイクターミナルゲーム形式で体験学習（UID/GID・Capability・SUID・sudo・/proc・namespace）。 |
| [260521](260521/) | GitHub Pages上で動作するチャットアプリを構築。OpenAI API版とGemini API版の2種類を実装。APIキーはlocalStorageのみ保存。Gemini版（gemini-2.5-flash）は無料枠で動作確認済み。 |
| [260525](260525/README.md) | RAGの学習記録。Phase 1の実装と、Phase 2〜6のChromaDB・LCEL・PDF対応・検索比較・ローカルWeb画面を収録。 |
| [260630](260630/) | システムプロンプト（プリプロンプト）をユーザーに意識させず自動注入するチャットアプリを構築。Gemini APIの`systemInstruction`を使い「生成AIシステムアーキテクト」専門家AIにチューニング。動作確認済み。 |
| [260701](260701/) | AI箱庭シミュレーション。複数のAIペルソナを実在の地図（渋谷駅周辺）上で1日分行動させ、架空のコーヒーショップへの購買行動をシナリオ間で比較し、モデルが生成した行動理由をJSONで記録。Python製ターン制シミュレータ(v1)。 |
| [260702](260702/) | ブロックチェーンの学習記録。自作チェーン、Hardhat上のスマートコントラクト、Gemini APIの審査結果をハッシュで照合する実験まで、[フェーズ1〜3](260702/work_log.md#次のステップ)を完了。 |
| [260804](260804/) | 機械学習・ディープラーニングの学習記録。WSL環境でStage 0（環境構築）からStage 14（音声処理）まで完了。 [ロードマップ](260804/roadmap.md)・[作業ログ](260804/work_log.md) |
| [260805](260805/) | 静的サイトのホスティング方針（GitHub Pages/Netlify/Vercel使い分け）の調査・整理、および外部エージェントランタイム（ponytail/Hermes Agent等）のGitHub API裏取り調査。 |
| [260905](260905/) | 忘却曲線を使う間隔反復フラッシュカードアプリ。UIはAgent Skill `anthropics/skills@frontend-design` を使って設計。データベーススペシャリスト・簿記2級・AZ-900の3セット（計433枚）を収録し、カード一覧の頻度絞り込みと並べ替えに対応。 |
| [261014](261014/) | Codex移行・GitHub認証・Pages公開の記録と、[今後の開発企画](261014/next_project_plan.md)。広い開発力とAI/MLを重視して7案を再評価し、MLOps・CI基盤・自作DBなどを個別の詳細作業計画に整理。 |
| [261021](261021/) | UCI Bike Sharingを題材に、時系列リーク対策・再現学習・MLflow登録・版固定API・承認付きモデル切り替え・遅延ラベル監視を扱うMLOps基盤。[最新差分監査](261021/docs/evidence.md#20261030-checkpoint-review)と[優先度・難易度・Sol/Luna別の残作業](261014/plan_mlops.md#remaining-work-20261030)を記録。 |
| [261109](261109/) | デスクトップAI環境と実験記録。[環境構築・Ollama](261109/environment.md)、[開発AIツール](261109/coding_tools.md)、[ComfyUI画像](261109/image_experiments.md)・[動画](261109/video_experiments.md)、[公開手順の履歴](261109/publishing_history.md)へ種類別に整理。 |
| [261117](261117/) | CI Runner。GitHub Webhookでジョブを受け付け、Dockerでの隔離実行、Worker停止時の復旧、管理画面での結果確認を扱う。 |
| [261118](261118/) | Database Engine。自作の永続KVエンジンで追記ログ、索引の再構築、プロセス停止からの復旧を検証する。 |
| [261119](261119/) | PCAP Analyzer。保存済みPCAPからパケット、双方向フロー、DNSの問い合わせと応答を集計し、端末表やJSONで出力する。 |
| [261125](261125/) | リアルタイム共同編集アプリのMVPが完成。切断中の編集と再同期、権限の失効、SQLiteのバックアップと復元を検証した。[紹介資料とデモ動画](https://kenobix.github.io/Claude_practice/261125/) |
| [261126](261126/) | 自作言語とVM。整数と真偽値を持つ小さな言語を設計し、構文木の直接評価とバイトコード実行の結果を比較する。 |
| [261128](261128/) | ファイル同期ソフト。2クライアントと1ハブで、競合・削除・障害復旧を検証した。[紹介資料とデモ動画](https://kenobix.github.io/Claude_practice/261128/) |
| [261130](261130/) | 第2期開発計画。主力2企画は正式受入済み。後続のOptimization Labを開始。 |
| [261201](261201/) | System Verification Lab（正式受入済み）。TLA+モデルで単一writerのKVエンジンの復旧を検証し、早期応答の反例を回帰試験に使う。 |
| [261202](261202/) | MiniLM Lab（正式受入済み）。小規模な言語モデルのデータ分割、Tokenizer、学習と評価を検証し、CPU推論でKV Cacheの有無を比較する。 |
| [261204](261204/) | 第3期開発。GPU Performance Labの予備計測と正式保留、[成果とコードリーディング](261204/README.md#第3期の総括)。 |
| [261205](261205/) | Optimization Lab。合成データの勤務シフトを求める探索法と独立検査器を実装し、求解結果を比較した。 |
| [261206](261206/) | スカラー・テンソル自動微分。計算グラフの逆伝播、ブロードキャスト、行列積の勾配を固定例で確かめる。 |
| [261207](261207/) | Token Efficiency Lab。Codexの観測トークンを集計し、品質を維持する効率化の比較を計画。 |
| [261208](261208/) | Stream Processing Engine。イベント時刻とwatermarkで窓を確定し、遅延・重複イベントを扱うCPU向け集計器。 |
| [261209](261209/) | Search Engine MVP（正式受入済み）。転置索引とBM25の順位を、手計算と全件走査で照合した。 |
| [261210](261210/) | CPU推論ランタイム。固定shapeの合成MLPで、演算順、中間値のバッファー再利用、int8重みを検証する。 |
| [261211](261211/) | 分散KV・Raftシミュレーター。固定3ノードで、リーダー選挙、ログ複製、分断や停止からの復旧を検証する。 |
| [261212](261212/) | 自作SQL実行器。SELECTの解析から実行までを追い、等値結合と索引検索の結果をSQLiteと照合する。 |

---

## GitHub Pages — 公開ページ一覧

| ページ | URL |
|--------|-----|
| トップ | [kenobix.github.io/Claude_practice/](https://kenobix.github.io/Claude_practice/) |
| 初学者向け技術用語集 | [docs/engineering/glossary.html](https://kenobix.github.io/Claude_practice/docs/engineering/glossary.html) |
| ポートフォリオ | [260502/kenshin/ui_kits/portfolio/](https://kenobix.github.io/Claude_practice/260502/kenshin/ui_kits/portfolio/) |
| 紹介アニメーション | [260502/kenshin/intro/](https://kenobix.github.io/Claude_practice/260502/kenshin/intro/) |
| 提案デッキ | [260502/kenshin/ui_kits/deck/](https://kenobix.github.io/Claude_practice/260502/kenshin/ui_kits/deck/) |
| ワンページャー | [260502/kenshin/ui_kits/onepager/](https://kenobix.github.io/Claude_practice/260502/kenshin/ui_kits/onepager/) |
| Linux権限ハッキングラボ（Topic 1） | [260510/01_linux_permissions/](https://kenobix.github.io/Claude_practice/260510/01_linux_permissions/) |
| OpenAI チャットアプリ | [260521/](https://kenobix.github.io/Claude_practice/260521/) |
| Gemini チャットアプリ | [260521/gemini.html](https://kenobix.github.io/Claude_practice/260521/gemini.html) |
| 生成AIシステムアーキテクト相談室 | [260630/](https://kenobix.github.io/Claude_practice/260630/) |
| 忘却曲線フラッシュカードアプリ | [260905/](https://kenobix.github.io/Claude_practice/260905/) |
| CI Runner デモ | [261117/demo/](https://kenobix.github.io/Claude_practice/261117/demo/) |
| CPU推論ランタイム | [261210/cpu-inference/](https://kenobix.github.io/Claude_practice/261210/cpu-inference/) |
| 分散KV・Raft | [261211/raft-kv/](https://kenobix.github.io/Claude_practice/261211/raft-kv/) |
| 自作SQL実行器 | [261212/sql-executor/](https://kenobix.github.io/Claude_practice/261212/sql-executor/) |

`261210`〜`261212`は配置を示す管理用IDです。開発日と受入日は、各製品の記録を参照してください。

3製品の旧Pages URL（`261206/<製品>/`）では、入口と仕様・検証結果の移行先を案内します。HTMLページでは、JavaScriptが有効な場合にクエリとフラグメントを引き継ぎます。GitHubの`main`を指す旧ソースファイルURLと、Pages上の旧ソース・固定データの直リンクには、新しいパスを使ってください。移行前の配置は[基準コミットのツリー](https://github.com/kenobix/Claude_practice/tree/564b999fb1a3b9baa541d764480edb11e18a594b/261206)で確認できます。
