# 初学者向け技術用語集

このリポジトリのREADME、仕様、実装、試験を読むときに使う共通用語をまとめています。製品ごとの使い方や保証範囲は[日付別の確認一覧](glossary-coverage.md)からたどれます。

| 分野 | 主な用語 |
| --- | --- |
| [ソフトウェア設計・開発](#software) | API、データ契約、冪等性 |
| [データベース・SQL](#database) | KV、索引、トランザクション、WAL |
| [ネットワーク・セキュリティ](#network) | TCP、DNS、認証、ハッシュ |
| [分散システム](#distributed) | Raft、過半数、コミット、watermark |
| [OS・コンパイラ・実行環境](#runtime) | プロセス、コンテナ、AST、VM |
| [機械学習・深層学習](#ml) | データリーク、勾配、チェックポイント、量子化 |
| [LLM・RAG・情報検索](#search) | トークン、KV Cache、RAG、BM25 |
| [数値計算・数理最適化](#numerical) | 浮動小数点、テンソル、自動微分、実行可能解 |
| [CI/CD・MLOps](#operations) | CI、成果物、品質ゲート、データドリフト |
| [フロントエンド・Web](#web) | DOM、WebSocket、localStorage |
| [テスト・品質保証・形式検証](#verification) | フィクスチャ、独立参照、変異テスト、不変条件 |
| [AIエージェント・トークン・権限管理](#agents) | MCP、コンテキスト、キャッシュ済みトークン、利用枠 |

<a id="software"></a>

## ソフトウェア設計・開発

| 用語 | かんたんな説明と例 |
| --- | --- |
| API（Application Programming Interface） | 別のプログラムから機能を使うための取り決めです。HTTPで呼び出す方法や、ライブラリの公開関数が例です。CLI（Command-Line Interface）ではコマンドを入力して操作します。 |
| スキーマ（schema）とデータ契約（data contract） | スキーマはデータの項目や型を定めます。データ契約では、時刻の単位や再送時の扱いなど、送り手と受け手が共有する意味や規則も定めます。[ストリーム集計の仕様](../../261208/README.md) |
| 状態機械（state machine） | 現在の状態と入力から、次に移れる状態を定めるモデルです。たとえばCIジョブが「待機中→実行中→完了」と進み、どこから取り消せるかを定めます。[状態遷移の設計](testing-and-reliability.md#状態遷移と観測点) |
| 冪等性（idempotency） | 同じ操作を繰り返しても、意図した効果が一度実行した場合と同じになる性質です。再送のたびに監査記録が増えるなど、観測できる応答や付随処理まで同じとは限りません。[ファイル同期の仕様](../../261128/file-sync/docs/protocol.md) |
| GitのコミットとSHA（commit / commit ID） | コミットはファイルの状態、親コミットなどを記録する単位です。このリポジトリの受入記録ではコミットIDで検査対象の版を指定します。[PRの統合と最新状態](development-workflow.md#prの統合と最新状態) |
| プルリクエスト（Pull Request、PR） | 変更を別のブランチに取り込む提案です。変更内容、レビュー、対象コミットのチェック結果を確認できます。[条件付きの自動受入](development-workflow.md#条件付きの自動受入) |

<a id="database"></a>

## データベース・SQL

| 用語 | かんたんな説明と例 |
| --- | --- |
| キー・バリュー（Key-Value、KV） | キーと値を組にするデータの持ち方です。たとえばキー `color` に値 `blue` を保存し、キーを指定して読み出します。[永続KVエンジン](../../261118/README.md) |
| SQL（Structured Query Language） | 表のデータを検索・変更する言語です。たとえば `SELECT name FROM users WHERE id = 2` は、条件に合う行の名前を読みます。[SQL実行器の対応範囲](../../261212/sql-executor/spec.md) |
| 索引（index）と全件走査（full scan） | 索引はキーなどから保存位置や候補を引くための補助データです。全件走査は表などの対象を順に読みます。候補が多い場合など、索引の維持と利用にも費用がかかるため、どちらを使うかは実行計画と計測で判断します。[SQLiteのクエリプランナー](https://www.sqlite.org/queryplanner.html) |
| 実行計画（query plan） | SQLの要求を満たすため、どの表をどう読み、どの順に絞り込みや結合を行うかを表した手順です。[SQL実行計画の照合](testing-and-reliability.md#sqlの実行計画と結果の照合) |
| トランザクション（transaction）とコミット（commit） | トランザクションは複数の更新などを一つにまとめる処理の単位です。コミットでその処理を確定し、ロールバック（rollback）で未確定の変更を取り消します。クラッシュ後に残る範囲はDBの設定や障害モデルも確認します。[SQLiteのトランザクション](https://www.sqlite.org/lang_transaction.html) |
| WAL（Write-Ahead Logging / Write-Ahead Log、先行書き込みログ） | 元のデータを上書きする前に、復旧に使う情報をログへ記録する方式、またはそのログです。SQLiteのWALモードでは変更ページとコミットの記録がWALに入り、チェックポイントで本体へ反映されます。[SQLiteのWAL](https://www.sqlite.org/wal.html) |
| 追記ログ（append-only log） | 既存の記録を更新せず、末尾へ新しい記録を足していく構造です。何のために先に書くかはWALの役割で、どこへ足すかは追記の構造です。永続KVエンジンでは追記ファイル自体がデータの記録で、再起動時にメモリの索引を作り直します。[永続KVのファイル形式](../../261118/kv-engine/docs/file-format.md) |
| 永続性（durability）と復旧（recovery） | 永続性は、定めた障害の後も確定した変更が残る性質です。復旧は、残ったデータから再開できる状態を作る処理です。プロセス停止後の再起動と、電源断後の復旧では確認範囲が異なります。[永続化と応答](testing-and-reliability.md#永続化と成功応答の順序) |

<a id="network"></a>

## ネットワーク・セキュリティ

| 用語 | かんたんな説明と例 |
| --- | --- |
| IP（Internet Protocol）、TCP（Transmission Control Protocol）、UDP（User Datagram Protocol） | IPはネットワーク間でパケットを届けるための規約です。TCPは順序付きのバイト列を届ける接続を提供します。UDPはデータグラム単位で送り、到着や順序の保証はアプリケーション側で必要に応じて扱います。[PCAP Analyzerの入力範囲](../../261119/pcap_analyzer/docs/spec.md) |
| DNS（Domain Name System） | 名前に対応する情報を問い合わせる仕組みです。たとえばAレコードを問い合わせると、名前に対応するIPv4アドレスを得られます。[DNSの観測限界](../../261119/pcap_analyzer/docs/dns_observation_limit.md) |
| TLS（Transport Layer Security）とHTTPS | TLSは通信相手の確認や通信内容の保護を行う規約です。HTTPSはHTTPをTLSで保護して使います。[TLS 1.3仕様](https://www.rfc-editor.org/rfc/rfc8446.html) |
| 認証（authentication）と認可（authorization） | 認証は相手が誰かを確認します。認可は確認した相手に、ある操作を許してよいか判断します。共同編集ならログインの確認と、対象の文書を編集できるかの確認がそれぞれ必要です。[共同編集の権限](../../261125/docs/phase3-access.md) |
| APIキー（API key）とPAT（Personal Access Token） | APIキーやPATはサービスへ提示する認証情報です。許される操作や管理方法は発行元によって異なります。[認証情報と操作経路](environment-and-operations.md#操作経路ごとの実効権限) |
| ハッシュ（hash）、SHA-256、CRC | ハッシュは入力から照合用の値を計算します。SHA-256は暗号学的ハッシュ関数で、入力から照合用の値を一方向に計算します。暗号化は復号できる形式で内容を保護するために使い、作成者の確認には電子署名などの手掛かりを使います。CRC（Cyclic Redundancy Check）は主に偶発的なデータ破損の検出に使います。[KVのCRC](../../261118/kv-engine/docs/file-format.md) |
| Webhook | サービス上でイベントが起きたとき、登録された受け手にHTTPなどで知らせる仕組みです。CI RunnerではGitHubからの通知を受け、署名と配送IDを確認します。[Webhookの受付と再送](testing-and-reliability.md#webhookの署名重複排除受付応答) |

<a id="distributed"></a>

## 分散システム

| 用語 | かんたんな説明と例 |
| --- | --- |
| 複製（replication）と分断（network partition） | 複製は別のノードにもデータや操作履歴を持たせることです。分断は一部のノード間で通信できない状態です。分断中はノードが動いていても、互いに同じ記録を持つとは限りません。 |
| 合意（consensus）とRaft | 合意は複数のノードの間で、採用する値や操作の順序を決める問題です。Raftはリーダーを選び、操作ログを複製しながら合意するアルゴリズムです。[Raft原論文](https://raft.github.io/raft.pdf) |
| 過半数（majority）とクォーラム（quorum） | クォーラムは操作を進めるのに必要な参加ノードの集合です。Raftの固定3ノードなら過半数である2ノードが必要です。過半数の集合を二つ選ぶと、必ず共通のノードが含まれます。 |
| ログのコミット（commit）と状態機械への適用（apply） | Raftではコミットによってログ上の操作が確定し、各ノードが確定済みの操作を順に適用して手元の状態を更新します。どの時点でクライアントに成功を返すかは実装の契約です。[Raftの成功応答と再起動](../../261211/raft-kv/spec.md) |
| トゥームストーン（tombstone） | 削除を伝えるために残す記録です。同期先へ「この名前の最新版は削除済み」と伝え、古いコピーからの復活を防ぐために使います。[ファイル同期の競合と削除](../../261128/file-sync/docs/conflicts.md) |
| イベント時刻（event time）、窓（window）、ウォーターマーク（watermark） | イベント時刻は出来事が起きた時刻です。窓は集計する時間の区間です。ウォーターマークはイベント時刻上で処理がどこまで進んだかを表し、窓を閉じる判断に使います。閉じ方や遅いデータの扱いは実装ごとに決まります。[Apache Beamのガイド](https://beam.apache.org/documentation/programming-guide/#watermarks-and-late-data) |
| 重複排除（deduplication） | 同じ入力を複数回数えないようにする処理です。識別方法、保持期限、同じIDで内容が違うときの規則を決めます。[ストリーム集計の仕様](../../261208/README.md) |

<a id="runtime"></a>

## OS・コンパイラ・実行環境

| 用語 | かんたんな説明と例 |
| --- | --- |
| プロセス（process）とスレッド（thread） | プロセスは実行中のプログラムの単位で、通常は独自の仮想アドレス空間を持ちます。スレッドはプロセス内で実行を進める単位で、同じプロセスのメモリを共有できます。 |
| 標準入出力（standard streams、stdio） | プログラムが受け取る標準入力（stdin）、通常結果を出す標準出力（stdout）、診断を出す標準エラー（stderr）です。MCPのstdio接続ではstdinとstdoutを規約のメッセージに使います。[MCPのstdio仕様](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports#stdio) |
| コンテナ（container）、イメージ（image）、名前空間（namespace） | イメージは実行に使うファイルや設定のひな型です。コンテナはそれを使って起動する隔離された実行環境で、通常はホストのカーネルを共有します。Linuxの名前空間はプロセスから見えるPIDやネットワークなどを分けます。[コンテナとホストの権限](environment-and-operations.md#ホストのファイル権限と非rootのコンテナ) |
| `fsync`（ファイルの同期） | OSに、ファイルの変更を記憶装置へ反映するよう要求する操作です。ファイル名の作成・置換などを永続化するには、親ディレクトリの同期も考慮します。[Linux fsync(2)](https://man7.org/linux/man-pages/man2/fsync.2.html) |
| 字句解析（lexing）、構文解析（parsing）、AST | 字句解析では文字列を数字や記号などの単位に区切ります。構文解析ではその並びを文法に従って組み立てます。AST（Abstract Syntax Tree、抽象構文木）は式や文の入れ子を表す木です。[自作言語の仕様](../../261126/docs/language_spec.md) |
| バイトコード（bytecode）と仮想マシン（Virtual Machine、VM） | バイトコードは処理系が読める命令列です。自作言語のVMはこの命令を実行するプログラムを指します。この文脈でのVMは、仮想のPCにOSを起動する仮想マシンとは実行対象が異なります。[バイトコード仕様](../../261126/docs/bytecode.md) |
| ウォールクロック（wall clock）と単調時計（monotonic clock） | ウォールクロックは日時を示し、時刻合わせの影響を受けます。単調時計は値が逆戻りしないため、経過時間やタイムアウトの計測に使います。[時計調査の用語](../../261021/docs/architecture.md#glossary--時計調査とci証拠の用語) |

<a id="ml"></a>

## 機械学習・深層学習

| 用語 | かんたんな説明と例 |
| --- | --- |
| 特徴量（feature）、ラベル（label）、目的値（target） | 特徴量はモデルに渡す予測の材料です。ラベルや目的値は学習や評価で予測と比較する値です。需要予測なら過去の貸出台数が特徴量、予測対象時間の貸出台数が目的値です。[需要予測の例](../../261021/docs/architecture.md#glossary--データと予測) |
| 訓練・検証・最終テスト（train / validation / test） | 訓練でモデルを学習し、検証で設定や候補を選び、取り置いた最終テストで選定後の結果を調べます。[データの分割](ml-engineering.md#データの利用条件と分割) |
| データリーク（data leakage） | 評価時や運用時には使えない情報が学習やモデル選定に混ざることです。たとえば明日の需要予測に、予測時点でまだ知らない明日の実績を入れると、実際より成績が良く見えます。[需要予測の例](../../261021/docs/architecture.md#glossary--データと予測) |
| 損失（loss）と勾配（gradient） | 損失は予測の誤りなどを数値にした学習の基準です。勾配は各パラメーターを少し変えたときの損失の変化を表し、更新方向を決める材料になります。[逆モード自動微分](ml-engineering.md#逆モード自動微分と数値安定性) |
| 推論（inference） | 学習済みモデルに入力を渡して予測や生成を行うことです。学習では損失などを基にモデルのパラメーターを更新します。[推論性能の計測](ml-engineering.md#推論の正しさと性能計測) |
| チェックポイント（checkpoint） | 中断後に処理を再開するための保存点です。学習を同じ条件で再開するため、重みのほかに最適化器や乱数の状態などを保存する場合があります。SQLiteではWALの情報をDB本体へ反映する操作を指します。[学習の保存点](ml-engineering.md#学習予算とcheckpoint)・[SQLiteのチェックポイント](https://www.sqlite.org/wal.html#ckpt) |
| 量子化（quantization） | 実数などの値を、より少ない種類の値で近似する方法です。浮動小数点の重みを8ビット整数で表現すれば、重み本体の容量は減ります。実行時間は対応する演算、変換の費用、メモリ転送などにも左右されます。[ONNX Runtimeの量子化解説](https://onnxruntime.ai/docs/performance/model-optimizations/quantization.html) |

<a id="search"></a>

## LLM・RAG・情報検索

| 用語 | かんたんな説明と例 |
| --- | --- |
| 大規模言語モデル（Large Language Model、LLM） | 多くのテキストなどから学習し、言語の入力を処理するモデルです。自己回帰型の生成では、入力と既出のトークンを使って次のトークンを予測します。 |
| トークン（token）とトークナイザー（tokenizer） | トークンは文字列をモデルへ渡すときの単位です。トークナイザーは文字列をトークンIDの列へ変換します。一語が複数トークンに分かれることがあり、同じ文章でも方式により個数が異なります。[MiniLMの例](../../261202/README.md) |
| AttentionとTransformer | Attention（注意機構）は、その位置の表現を作るために他の位置の情報を重み付けして集めます。TransformerはAttentionなどを組み合わせたモデルの構成です。[Transformer原論文](https://arxiv.org/abs/1706.03762) |
| KV Cache（Key-Value Cache） | 生成時に、すでに処理したトークンのAttention用のキーと値を保持する仕組みです。次のトークンを生成するときの再計算を減らす代わりに、メモリを使います。ここでのKVはAttentionの内部の値です。[MiniLMのCPU推論](../../261202/docs/l4_inference.md) |
| 埋め込み（embedding）とコサイン類似度（cosine similarity） | 埋め込みは文章などを数値の並びで表したものです。コサイン類似度は二つのベクトルの向きの近さを調べます。学習済みの埋め込みを使う検索と、単語の出現回数から作るベクトルによる検索があります。[ローカルRAG](../../260525/README.md) |
| RAG（Retrieval-Augmented Generation、検索拡張生成） | 質問を受けて資料を検索し、得られた文章などを根拠として生成モデルへ渡す方法です。資料の更新はモデルの重みを更新する学習とは別です。[RAG原論文](https://arxiv.org/abs/2005.11401) |
| 転置索引（inverted index）とポスティング（posting） | 語から、その語が現れる文書へ引ける索引です。語に対応する文書IDや語の出現回数をポスティングに記録します。[検索エンジンの仕様](../../261209/README.md) |
| BM25（Best Match 25）とTop-k | BM25はクエリ語の出現頻度、珍しさ、文書の長さを使って文書を採点する方式です。Top-kはスコアなどで並べた上位最大k件を指します。[Okapiの報告](https://www.microsoft.com/en-us/research/publication/okapi-at-trec-3/)・[計算式と同点規則](../../261209/README.md) |

<a id="numerical"></a>

## 数値計算・数理最適化

| 用語 | かんたんな説明と例 |
| --- | --- |
| 浮動小数点（floating point）と許容誤差（tolerance） | 浮動小数点は実数を限られた精度で表す形式です。丸めにより数学上同じ計算でも差が出る場合があるため、正しさの比較では許容する絶対誤差や相対誤差を定めます。 |
| テンソル（tensor）とshape | 数値計算の実装では、テンソルは多次元の数値配列として扱われます。shapeは各軸の要素数です。たとえばshape `(2, 3)` は2行3列を表します。 |
| ブロードキャスト（broadcasting） | 互換性のあるshapeをそろえて要素ごとの演算を行う規則です。`(2, 3)` の各行にshape `(3,)` の値を同じように足せます。[テンソル自動微分の仕様](../../261206/tensor-spec.md) |
| 計算グラフ（computation graph）と逆モード自動微分（reverse-mode automatic differentiation） | 計算グラフは演算と入力の依存関係です。逆モードは出力から逆にたどり、連鎖律で各入力への微分を計算します。たとえば `y = (2x)²` なら `dy/dx = 2(2x) × 2 = 8x` です。[自動微分の実装方針](ml-engineering.md#逆モード自動微分と数値安定性) |
| 有限差分（finite difference） | 入力を少し変え、出力の差から微分を近似する方法です。刻み幅や丸めの影響があるため、解析式などと組み合わせて自動微分の結果を調べます。[テンソルの検証](../../261206/tensor-results.md) |
| 決定変数、制約、目的関数（decision variable / constraint / objective function） | 決めたい値が決定変数、満たす必要のある条件が制約、良さを採点して最大・最小にしたい式が目的関数です。勤務表なら、誰が働くかが変数、必要人数が制約、希望との違いが目的に使われます。[最適化のモデル](optimization-engineering.md#業務要件からモデルを作る) |
| 実行可能解、最適解、下界（feasible solution / optimal solution / lower bound） | 実行可能解はすべての制約を満たします。最適解は実行可能解の中で目的の値が最も良い解です。最小化の下界は最適値がそれを下回らない値で、候補の目的値と比べて改善の余地を調べます。[終了状態と下界](optimization-engineering.md#終了状態と下界を公開する) |

<a id="operations"></a>

## CI/CD・MLOps

| 用語 | かんたんな説明と例 |
| --- | --- |
| CI（Continuous Integration、継続的インテグレーション）とCD | CIは変更を頻繁に統合し、自動ビルドや試験で確認する進め方です。CDはContinuous Delivery（いつでも配信できる状態を保つ）、またはContinuous Deployment（条件を満たした変更を自動配信する）を指します。 |
| ランナー、ワーカー、キュー（runner / worker / queue） | ランナーはジョブの実行環境や実行役です。ワーカーは処理を担当するプロセスなどで、キューは仕事の待ち行列です。[CI Runnerの実行経路](../../261117/README.md) |
| 成果物（artifact） | 処理が残すファイルなどです。CIでは試験結果、学習ではモデルファイルなどを指します。用途や生成元の版を確かめて使います。 |
| MLOps（Machine Learning Operations）とモデルレジストリ（model registry） | MLOpsは機械学習モデルを作り、評価し、配信後も監視する運用です。モデルレジストリはモデルの版と付随情報を管理します。[需要予測基盤の設計](../../261021/docs/architecture.md) |
| 品質ゲート（quality gate） | 次の工程へ進めるための判定条件です。モデルの登録、配信許可、配信後の監視にはそれぞれ条件を定められます。[需要予測の品質ゲート](../../261021/docs/architecture.md#品質ゲートと監視) |
| データドリフト（data drift）と遅延ラベル（delayed label） | データドリフトは、入力などの分布が基準と比べて変わることです。遅延ラベルは予測の後になって得られる実績値です。入力分布の変化と、実績で測った予測誤差は別の観測です。[需要予測の監視](../../261021/docs/architecture.md#品質ゲートと監視) |

<a id="web"></a>

## フロントエンド・Web

| 用語 | かんたんな説明と例 |
| --- | --- |
| DOM（Document Object Model）とコンポーネント（component） | DOMはブラウザーがページの見出しやボタンなどを木構造で扱う仕組みです。コンポーネントはボタンやカードなどの表示・動作を再利用できる単位です。 |
| 静的サイトとサーバー処理（static site / server-side processing） | 静的サイトでは用意したHTML、CSS、JavaScriptなどを配ります。配られたJavaScriptはブラウザーでAPIを呼べます。APIキーをサーバー側に保管し、代理でAPIを呼ぶ構成にはサーバー処理が必要です。[ホスティング方針](../../260805/hosting_policy.md) |
| WebSocket | 接続を保ち、ブラウザーとサーバーの双方からメッセージを送れる規約です。共同編集では接続中の更新の伝達に使います。永続保存の有無はアプリの応答仕様で決まります。[共同編集の同期仕様](../../261125/docs/phase1-protocol.md) |
| `localStorage` とIndexedDB | いずれも同じオリジンのブラウザー内にデータを保存する仕組みです。前者はキーと文字列、後者は構造化データを扱えます。ブラウザー内に保存した値は、同じオリジンで動くコードがアクセスできる範囲を考慮します。[Web Storage仕様](https://html.spec.whatwg.org/multipage/webstorage.html#the-localstorage-attribute)・[IndexedDB仕様](https://w3c.github.io/IndexedDB/) |

<a id="verification"></a>

## テスト・品質保証・形式検証

| 用語 | かんたんな説明と例 |
| --- | --- |
| フィクスチャ（fixture）とオラクル（test oracle） | フィクスチャは試験に用意した入力や初期状態です。オラクルは出力が正しいかを判断する根拠で、仕様から導いた手計算や独立参照などを使います。[期待値の根拠](testing-and-reliability.md#期待値の根拠と検証範囲) |
| 独立参照（independent reference）と回帰試験（regression test） | 独立参照は製品と同じ欠陥を共有しないよう、別のアルゴリズムや計算方法で期待値を出します。回帰試験は直した不具合が戻ったり、既存の動作が壊れたりしていないか確かめます。 |
| 変異テスト（mutation testing） | 意図的に一部を変えたコードを試し、試験がその違いを検出できるか確かめる方法です。たとえば窓の確定条件を `<=` から `<` に変えて、境界試験で検出できるかを見ます。[ストリーム集計の受入](../../261208/README.md) |
| 不変条件（invariant）と反例（counterexample） | 不変条件は到達可能なすべての状態で満たしたい条件です。反例はその条件が破れるまでの状態や操作の並びです。[形式検証の進め方](formal-verification.md) |
| TLA+（Temporal Logic of Actionsに基づく仕様記述言語）とTLC | TLA+で状態や遷移を記述し、TLCで指定したモデルの状態を探索します。有限にしたモデルの探索結果は、その設定とモデル化した性質に対するものです。[TLA+の公式ツール資料](https://lamport.azurewebsites.net/tla/tools.html) |
| フォールトインジェクション（fault injection） | 試験でI/O失敗やプロセス停止などを意図的に発生させ、どこまで操作が進み、何を復旧できるか確かめます。[停止点とI/O障害](testing-and-reliability.md#停止点複合io障害並行操作) |
| レイテンシ、p95、スループット（latency / 95th percentile / throughput） | レイテンシは一回の処理にかかる時間、p95は測定値の95パーセンタイル、スループットは単位時間あたりの処理量です。同じp95でも処理量が同じとは限らず、条件や計算方法をそろえて比較します。[性能測定の条件](development-workflow.md#性能測定の条件) |

<a id="agents"></a>

## AIエージェント・トークン・権限管理

| 用語 | かんたんな説明と例 |
| --- | --- |
| AIエージェント（AI agent）とスキル（skill） | AIエージェントは目的に向けて、モデルの判断でツールを使ったり、処理を続けたりする仕組みです。このリポジトリのスキルは、特定の作業の手順や参照先をまとめた指示です。[リポジトリの共通指示](../../AGENTS.md) |
| MCP（Model Context Protocol） | AIアプリがツールや資料などへ接続するための通信規約です。[Skills MCP](../../260413/work_log.md)では、スキルを読むための機能をMCPのツールとして公開します。[MCPの通信仕様](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports) |
| コンテキスト（context）とシステム指示（system instruction） | コンテキストは、一回のモデル処理に渡す指示や会話、資料などの情報です。システム指示はアプリがモデルの役割や応答方針として渡す指示です。[チャットアプリの例](../../260630/work_log.md) |
| キャッシュ済み入力トークン（cached input tokens） | 入力のうち、以前と共通する部分に対する処理を再利用できたと報告されたトークンです。入力総数に含まれる内訳です。[OpenAI APIのプロンプトキャッシュ](https://developers.openai.com/api/docs/guides/prompt-caching) |
| 契約利用枠（usage limits / quota） | 契約やサービス側のルールで定められる利用の上限です。トークンの内訳とは異なる観測で、集計したトークン数から利用枠の残量や請求額を直接求められるとは限りません。[Token Efficiency Labの計測](../../261207/baseline.md) |
| サンドボックス（sandbox）と実効権限（effective permissions） | サンドボックスは実行する操作を囲って制限する仕組みです。実効権限は、その操作経路で実際に読み書き・通信などが許される範囲です。[操作経路ごとの実効権限](environment-and-operations.md#操作経路ごとの実効権限) |
