# AI & Software Practice

生成AI・機械学習・ソフトウェア基盤の実装と検証をまとめたリポジトリです。各プロジェクトからコード、再現手順、検証結果に進めます。

[主要プロジェクト](#主要プロジェクト) · [技術分野別の一覧](#技術分野別のプロジェクト一覧) · [公開ページ](#github-pages--公開ページ一覧) · [共通資料と用語集](#共通技術資料用語集) · [過去のログ](#過去の開発学習ログ)

<!-- BEGIN PROJECT CATALOG -->

## 主要プロジェクト

| プロジェクト | 実装と検証の範囲 | 資料 |
| --- | --- | --- |
| CPU推論ランタイム | 固定形状の多層パーセプトロンを実行し、中間バッファーを再利用します。int8の重みにも対応します。<br>固定の合成入力で独立した参照計算と照合し、量子化による誤差とCPU上の実行時間を測定。 | [実装](261210/cpu-inference/runtime.py)・[技術資料](261210/cpu-inference/README.md)・[検証記録](261210/cpu-inference/results.md)・[公開解説](https://kenobix.github.io/Claude_practice/261210/cpu-inference/) |
| MiniLM Lab | 合成文の分割、トークナイザー、小規模言語モデルの学習・再開、テキスト生成を実装しました。<br>同じ方法で作った合成文の固定テストで評価し、CPUのFP32で有効な全位置の出力をKV Cacheの有無で照合。 | [実装](261202/src/)・[技術資料](261202/docs/l4_inference.md)・[検証記録](261130/README.md#minilm-labのcpu推論とkv-cache)・[公開解説](https://kenobix.github.io/Claude_practice/261130/#minilm-labのcpu推論とkv-cache) |
| 自動微分エンジン | スカラーとランク0〜2のテンソルを対象に、計算グラフを逆向きにたどって一次微分を求めます。<br>スカラーを手計算と中心差分で、テンソルをCPU版PyTorchで照合。 | [実装](261206/autodiff_lab/)・[技術資料](261206/README.md)・[検証記録](261206/tensor-results.md)・[公開解説](https://kenobix.github.io/Claude_practice/261206/) |
| 自作SQL実行器 | メモリ内の表を対象にSELECTを解析し、索引による等値検索や2表の等値結合を実行します。<br>固定入力で三値論理や結合の結果をSQLiteと照合し、索引の有無で実行時間を比較。 | [実装](261212/sql-executor/mini_sql/)・[技術資料](261212/sql-executor/README.md)・[検証記録](261212/sql-executor/results.md)・[公開解説](https://kenobix.github.io/Claude_practice/261212/sql-executor/) |
| 検索エンジン | 転置索引とBM25で文書を採点し、上位の検索結果を返します。<br>固定の合成文書とクエリを使い、順位とスコアを手計算と独立した全件走査で照合。 | [実装](261209/search_engine/)・[技術資料](261209/README.md#実行方法)・[検証記録](261209/work_log.md#検証結果)・[公開手順](https://kenobix.github.io/Claude_practice/261209/#実行方法) |
| 永続KVエンジン | 追記ログにキーと値を保存し、再起動時に索引を再構築します。<br>プロセス強制終了とI/O障害を使い、同期後に成功を返した更新の復旧を検証。 | [実装](261118/kv-engine/)・[技術資料](261118/README.md)・[検証記録](261118/kv-engine/docs/mvp-acceptance.md)・[公開解説](https://kenobix.github.io/Claude_practice/261118/) |
| 分散KV・Raftシミュレーター | 固定3ノードでリーダー選挙、ログ複製、保存状態からの再起動をシミュレートします。<br>分断と停止後の回復を決定的な入力で試し、TLCで有限の状態・故障モデルを検査。 | [実装](261211/raft-kv/raft.py)・[技術資料](261211/raft-kv/README.md)・[検証記録](261211/raft-kv/results.md)・[公開解説](https://kenobix.github.io/Claude_practice/261211/raft-kv/) |
| ファイル同期ソフト | 単一ハブを介して作成・更新・削除を同期し、同時編集の競合と再送を扱います。<br>同一マシン上の2クライアントと1ハブで、競合・削除・障害復旧を検証。 | [実装](261128/file-sync/)・[技術資料](261128/README.md)・[検証記録](261128/file-sync/docs/acceptance.md)・[紹介・動画](https://kenobix.github.io/Claude_practice/261128/) |
| 自作言語とVM | 整数と真偽値を扱う言語を解析し、構文木の評価とスタックVMの両方で実行します。<br>固定例と生成例で2つの実行経路を照合し、不正な命令列を拒否することを確認。 | [実装](261126/tiny_language/)・[技術資料](261126/README.md)・[検証記録](261126/docs/acceptance.md)・[公開解説](https://kenobix.github.io/Claude_practice/261126/) |
| System Verification Lab | 単一writerのKVエンジンで、成功応答と停止後のデータ復旧の関係をモデル化します。<br>有限状態モデルで早期応答の反例を見つけ、固定版KVエンジンのプロセス障害試験に反映。 | [実装](261201/spec/Durability.tla)・[技術資料](261201/docs/mapping.md)・[検証記録](261130/README.md#system-verification-labのgo回帰試験)・[公開解説](https://kenobix.github.io/Claude_practice/261130/#system-verification-labのgo回帰試験) |
| PCAP Analyzer | 保存済みPCAPから双方向フローやDNSの問い合わせ・応答を集計し、表やJSONで出力します。<br>合成入力と保存済みPCAPで欠測や容量上限を含む集計結果を検証。 | [実装](261119/pcap_analyzer/src/)・[技術資料](261119/README.md)・[検証記録](261119/pcap_analyzer/docs/mvp_acceptance.md) |
| CI Runner | GitHub Webhookでジョブを受け付け、固定の試験用コードをDockerで実行します。停止したWorkerのジョブは引き継げます。<br>GitHubの実配送と停止後の復旧を別々に試し、失効した実行権を持つWorkerの結果が採用されないことを確認。 | [実装](261117/ci_runner/src/)・[技術資料](261117/README.md)・[検証記録](261117/ci_runner/docs/p5-validation.md)・[復旧デモ](https://kenobix.github.io/Claude_practice/261117/demo/) |
| 自転車需要予測のMLOps基盤 | 時系列で学習・評価を分け、モデルの登録、版固定の予測、承認付き切り替え、遅延ラベルの監視を実装しました。<br>合成入力で運用経路を試験し、実データの候補は精度条件と配信判断を個別に評価。候補の配信は見送り。 | [実装](261021/src/bike_mlops/)・[技術資料](261021/docs/README.md)・[検証記録](261021/docs/evidence.md)・[公開解説](https://kenobix.github.io/Claude_practice/261021/) |
| リアルタイム共同編集アプリ | テキストの共同編集、切断中の端末内保存、再接続後の変更の合流を実装しました。<br>切断後の再同期、権限の失効、SQLiteのバックアップと復元を確認。 | [実装](261125/app/)・[技術資料](261125/README.md)・[検証記録](261125/docs/acceptance.md)・[紹介・動画](https://kenobix.github.io/Claude_practice/261125/) |

## 技術分野別のプロジェクト一覧

### AI・機械学習・LLM

- [CPU推論ランタイム](261210/cpu-inference/README.md)（受入済み · 261210）　固定形状の多層パーセプトロンを実行し、中間バッファーを再利用します。int8の重みにも対応します。
- [MiniLM Lab](261202/docs/l4_inference.md)（受入済み · 261202）　合成文の分割、トークナイザー、小規模言語モデルの学習・再開、テキスト生成を実装しました。
- [自動微分エンジン](261206/README.md)（受入済み · 261206）　スカラーとランク0〜2のテンソルを対象に、計算グラフを逆向きにたどって一次微分を求めます。
- [AI箱庭シミュレーション](260701/README.md)（試作 · 260701）　複数の生成エージェントの行動をターン制で進め、合成シナリオの購買行動を集計・比較します。

### データベース・情報検索・データ処理

- [自作SQL実行器](261212/sql-executor/README.md)（受入済み · 261212）　メモリ内の表を対象にSELECTを解析し、索引による等値検索や2表の等値結合を実行します。
- [検索エンジン](261209/README.md#実行方法)（受入済み · 261209）　転置索引とBM25で文書を採点し、上位の検索結果を返します。
- [永続KVエンジン](261118/README.md)（受入済み · 261118）　追記ログにキーと値を保存し、再起動時に索引を再構築します。
- [ストリーム処理エンジン](261208/README.md)（受入済み · 261208）　イベント時刻で窓集計し、watermarkで結果を確定します。遅延や重複も扱います。
- [ローカルRAG](260525/README.md)（受入済み · 260525）　文書のベクトル検索と語句検索を組み合わせ、回答とPDFの出典を返します。
- [勤務シフト最適化](261205/README.md)（受入済み · 261205）　合成シフトの割当を探索し、必須制約と希望休違反の重みを独立に検査します。

### 分散システム・並列処理

- [分散KV・Raftシミュレーター](261211/raft-kv/README.md)（受入済み · 261211）　固定3ノードでリーダー選挙、ログ複製、保存状態からの再起動をシミュレートします。
- [ファイル同期ソフト](261128/README.md)（受入済み · 261128）　単一ハブを介して作成・更新・削除を同期し、同時編集の競合と再送を扱います。

### ソフトウェア基盤・言語処理系

- [自作言語とVM](261126/README.md)（受入済み · 261126）　整数と真偽値を扱う言語を解析し、構文木の評価とスタックVMの両方で実行します。
- [System Verification Lab](261201/docs/mapping.md)（受入済み · 261201）　単一writerのKVエンジンで、成功応答と停止後のデータ復旧の関係をモデル化します。

### ネットワーク・セキュリティ

- [PCAP Analyzer](261119/README.md)（受入済み · 261119）　保存済みPCAPから双方向フローやDNSの問い合わせ・応答を集計し、表やJSONで出力します。
- [Linux権限ラボ](260510/01_linux_permissions/)（実装済み · 260510）　ブラウザ内の模擬端末でLinuxの権限とプロセス分離を学べます。

### CI/CD・MLOps・開発ツール

- [CI Runner](261117/README.md)（受入済み · 261117）　GitHub Webhookでジョブを受け付け、固定の試験用コードをDockerで実行します。停止したWorkerのジョブは引き継げます。
- [自転車需要予測のMLOps基盤](261021/docs/README.md)（実装済み · 261021）　時系列で学習・評価を分け、モデルの登録、版固定の予測、承認付き切り替え、遅延ラベルの監視を実装しました。
- [Skills MCPサーバー](260413/work_log.md)（機能追加を受入 · 260413）　スキル本文と付属ファイルの一覧・読み取りを標準入出力で提供します。

### Webアプリ・UI・デザイン

- [リアルタイム共同編集アプリ](261125/README.md)（受入済み · 261125）　テキストの共同編集、切断中の端末内保存、再接続後の変更の合流を実装しました。
- [開発管理ダッシュボード](260406/dashboard/README.md)（機能追加を受入 · 260406）　ローカルでタスクと作業時間を管理し、日次・週次レポートとタスク検索を提供します。
- [忘却曲線フラッシュカード](260905/README.md)（機能追加を受入 · 260905）　復習間隔を調整し、カードごとの忘却曲線を表示します。復習履歴はブラウザに保存します。
- [OpenAI・Geminiチャット](260521/README.md)（実装済み · 260521）　利用者が入力したAPIキーで各サービスを呼び出す、ブラウザ用チャットアプリです。
- [生成AIシステムアーキテクト相談室](260630/work_log.md)（実装済み · 260630）　Geminiのシステム指示で応答の役割を設定するブラウザ用チャットアプリです。
- [デザインシステムとUIキット](260502/kenshin/README.md)（実装済み · 260502）　共通の配色・書体・余白を使い、ポートフォリオ、提案資料、紹介アニメーションを制作しました。

### ゲーム・映像制作

- [Remotion紹介動画](260402/remotion_guide.md)（実装済み · 260402）　Reactで時間軸と画面を組み立て、Claude Codeの紹介動画をMP4に出力しました。
- [Claude Quest](260330/README.md)（試作 · 260330）　コマンドで移動やアイテム使用を指示するテキストアドベンチャーです。

## GitHub Pages — 公開ページ一覧

### サイト入口

- [GitHub Pagesトップ](https://kenobix.github.io/Claude_practice/)　プロジェクト、公開デモ、開発記録を探せます。
- [kenobix 技術ポートフォリオ](https://kenobix.github.io/Claude_practice/260502/kenobix/ui_kits/portfolio/)　代表プロジェクトの設計、実装、検証結果を読めます。

### 動作する製品・デモ

- [忘却曲線フラッシュカード](https://kenobix.github.io/Claude_practice/260905/)　ブラウザで復習と忘却曲線の表示を試せます。
- [CI Runnerの障害復旧デモ](https://kenobix.github.io/Claude_practice/261117/demo/)　記録済みの例を使い、Worker停止からジョブの結果確定までを順に確認できます。
- [OpenAIチャット](https://kenobix.github.io/Claude_practice/260521/)　利用にはOpenAIのAPIキーが必要です。開発時の記録ではAPI応答は未確認です。
- [Geminiチャット](https://kenobix.github.io/Claude_practice/260521/gemini.html)　利用にはGeminiのAPIキーが必要です。
- [生成AIシステムアーキテクト相談室](https://kenobix.github.io/Claude_practice/260630/)　システム指示付きのチャットです。利用にはGeminiのAPIキーが必要です。

### 技術解説・検証結果

- [リアルタイム共同編集の紹介](https://kenobix.github.io/Claude_practice/261125/)　切断復帰や再起動の実演と計測を確認できます。アプリを試すには手元でサーバーを起動します。 [共同編集の動画](https://kenobix.github.io/Claude_practice/261125/demo/collaboration.mp4)・[再起動の動画](https://kenobix.github.io/Claude_practice/261125/demo/restart.mp4)・[計測結果](https://kenobix.github.io/Claude_practice/261125/docs/experiments.html)
- [ファイル同期の紹介](https://kenobix.github.io/Claude_practice/261128/)　デモ動画で競合と障害復旧の操作を確認できます。同期は手元で実行します。 [デモ動画](https://kenobix.github.io/Claude_practice/261128/demo/file-sync.mp4)
- [CPU推論ランタイム](https://kenobix.github.io/Claude_practice/261210/cpu-inference/)　演算順、バッファー再利用、int8重みの扱いを確認できます。 [実行例](https://kenobix.github.io/Claude_practice/261210/cpu-inference/#実行例)・[仕様](https://kenobix.github.io/Claude_practice/261210/cpu-inference/spec.html)・[検証結果](https://kenobix.github.io/Claude_practice/261210/cpu-inference/results.html)
- [分散KV・Raftシミュレーター](https://kenobix.github.io/Claude_practice/261211/raft-kv/)　固定3ノードで選挙、複製、分断からの復旧を追えます。 [実行例](https://kenobix.github.io/Claude_practice/261211/raft-kv/#実行例)・[仕様](https://kenobix.github.io/Claude_practice/261211/raft-kv/spec.html)・[検証結果](https://kenobix.github.io/Claude_practice/261211/raft-kv/results.html)
- [自作SQL実行器](https://kenobix.github.io/Claude_practice/261212/sql-executor/)　SELECTの解析から、結合や索引を使った実行までを追えます。 [実行例](https://kenobix.github.io/Claude_practice/261212/sql-executor/#実行例)・[仕様](https://kenobix.github.io/Claude_practice/261212/sql-executor/spec.html)・[検証結果](https://kenobix.github.io/Claude_practice/261212/sql-executor/results.html)
- [自動微分の実行例](https://kenobix.github.io/Claude_practice/261206/)　スカラーとテンソルの逆伝播の例を確認できます。 [テンソルの検証結果](https://kenobix.github.io/Claude_practice/261206/tensor-results.html)
- [MiniLM LabのCPU推論](https://kenobix.github.io/Claude_practice/261130/#minilm-labのcpu推論とkv-cache)　最終受入の記録と、CPUでのテキスト生成・KV Cache比較の手順を読めます。
- [KVエンジンの形式検証と回帰試験](https://kenobix.github.io/Claude_practice/261130/#system-verification-labのgo回帰試験)　早期応答の反例を回帰試験に反映した手順と、最終受入の記録を読めます。
- [検索エンジンの実行方法](https://kenobix.github.io/Claude_practice/261209/#実行方法)　転置索引とBM25による検索を手元で試す手順です。
- [永続KVエンジンの解説](https://kenobix.github.io/Claude_practice/261118/)　ログの保存、索引の再構築、復旧の試し方を読めます。
- [ストリーム処理エンジンの仕様](https://kenobix.github.io/Claude_practice/261208/)　イベント時刻で窓を確定する条件と、遅延・重複の扱いを説明しています。
- [PCAP Analyzerの解説](https://kenobix.github.io/Claude_practice/261119/)　保存済みパケットからフローとDNSを集計する手順です。
- [自作言語とVMの解説](https://kenobix.github.io/Claude_practice/261126/)　構文木の評価とバイトコード実行を比較する手順です。
- [需要予測MLOps基盤の解説](https://kenobix.github.io/Claude_practice/261021/)　学習、配信の判断、監視の構成を読めます。
- [ローカルRAGの再現手順](https://kenobix.github.io/Claude_practice/260525/)　検索と出典表示を手元で試す手順です。
- [勤務シフト最適化の検証結果](https://kenobix.github.io/Claude_practice/261205/docs/o4-results.html)　合成シフトの固定入力で探索法とCP-SATの結果を比較しています。
- [開発管理ダッシュボードの解説](https://kenobix.github.io/Claude_practice/260406/dashboard/)　構成、起動方法、レポートの仕様を確認できます。
- [初学者向け技術用語集](https://kenobix.github.io/Claude_practice/docs/engineering/glossary.html)　分野ごとの用語と、このリポジトリでの適用例を引けます。
- [第4期プロダクトの品質監査](https://kenobix.github.io/Claude_practice/docs/phase4-quality-audit.html)　自動微分、CPU推論、Raft、SQLの再現・回帰試験をまとめています。

### インタラクティブ教材

- [Linux権限ラボ](https://kenobix.github.io/Claude_practice/260510/01_linux_permissions/)　模擬端末で権限とプロセス分離を体験できます。

### デザイン実験・その他

- [紹介アニメーションのデザイン見本](https://kenobix.github.io/Claude_practice/260502/kenshin/intro/)　架空の職歴と案件を使った、ブラウザ再生用のデザイン見本です。
- [提案デッキ](https://kenobix.github.io/Claude_practice/260502/kenshin/ui_kits/deck/)　架空の顧客と提案内容を使った、複数枚の提案資料のデザイン見本です。
- [ワンページャー](https://kenobix.github.io/Claude_practice/260502/kenshin/ui_kits/onepager/)　架空の実績とサンプルの連絡先を使った、1枚の提案資料のデザイン見本です。
- [Remotionで作った紹介動画](https://kenobix.github.io/Claude_practice/260402/out/ClaudeCodeVideo.mp4)　Reactで組み立て、書き出したMP4です。

<!-- END PROJECT CATALOG -->

ポートフォリオの旧URLは新しいサイトへ案内します。[刷新の記録](261207/pages-portfolio/README.md)

CPU推論ランタイム、分散KV・Raft、自作SQL実行器の旧公開ページは、現行の概要・仕様・検証結果へ案内します。旧ソースや固定データへの直リンクは現行のパスに更新してください。[移行前のツリー](https://github.com/kenobix/Claude_practice/tree/564b999fb1a3b9baa541d764480edb11e18a594b/261206)

## 共通技術資料・用語集

- [共通技術資料の索引](docs/engineering/README.md)で、設計、試験、形式検証、機械学習の資料を探せます。
- [初学者向け技術用語集](docs/engineering/glossary.md)と[プロジェクトごとの用語集](docs/engineering/glossary-coverage.md)で、用語の意味と実装での使い方を確認できます。
- プロジェクトと公開ページの一覧は[公開カタログ](docs/project-catalog.json)から生成します。[更新手順](docs/project-catalog.md)

## 過去の開発・学習ログ

日付ディレクトリは作業記録の識別子です。開発日、受入日、当時の実行環境は各記録で確認できます。

<details>
<summary>学習・技術調査</summary>

<!-- BEGIN PROJECT STUDIES -->

- [機械学習・深層学習の実装学習](260804/roadmap.md)（学習完了 · 260804）　環境構築から音声処理までの段階別実装と、手法ごとの再現手順を記録しました。
- [ブロックチェーン実装実験](260702/work_log.md)（学習完了 · 260702）　ハッシュ連鎖と署名検証を自作し、スマートコントラクトでAIの応答結果のハッシュを照合しました。
- [GPU Performance Lab](261204/README.md#第3期の総括)（後続工程は保留 · 261204）　GPU演算の実行時間と起動待ちを測り、モデル全体の実行時間への寄与を調べました。
- [Token Efficiency Lab](261207/README.md#実務比較)（後続工程は保留 · 261207）　開発作業の観測トークンを集計し、品質条件をそろえて比較する手順を整えました。

<!-- END PROJECT STUDIES -->

</details>

<details>
<summary>環境構築・運用・開発計画</summary>

- [GitHubへの初回push](260331/work_log.md)（260331）
- [Claudeのコネクタ設定と動作確認](260401/work_log.md)（260401）
- [Claude Codeの遠隔操作](260405/work_log.md)（260405）
- [OpenClawとOllamaの環境構築](260427/README.md)（260427）
- [静的サイトのホスティング方針](260805/hosting_policy.md)と[調査記録](260805/)（260805）
- [Codexへの移行と開発企画](261014/README.md)（261014）
- [デスクトップAIの環境構築と画像・動画実験](261109/README.md)（261109）
- [第2期の開発計画と成果](261130/README.md)（261130）

</details>
