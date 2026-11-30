# 計画レビューと原資料の対応

## v3.0全16章の反映先

| 章 | 反映先・判断 |
|---|---|
| 1・2・3 | [全体計画](next_project_plan.md)の主力・補助、背景、必須条件と保留11案 |
| 4 | [MiniLM](plan_minilm_lab.md) L0–L4、後続のカーネル判断 |
| 5 | [形式検証](plan_system_verification.md) V0–V4、仮定と反例 |
| 6 | [最適化](plan_optimization_lab.md) O0–O4、状態と検査器 |
| 7 | [予備評価](plan_agent_benchmark.md)と[Guard](plan_agent_guard.md)の独立MVP |
| 8・9・10 | [環境計画](plan_development_environment.md)の現状、候補別固定版、S0–S3と専門担当 |
| 11・12 | [全体計画](next_project_plan.md)のレビュー・予算・停止規則、[台帳](risk_register.md) |
| 13 | [入口とG0指示](README.md)、各文書の出典、終了条件 |
| 14 | 全体のゲート表、環境のG3、各個別計画の工程表 |
| 15 | [台帳](risk_register.md)のR01–R34。旧IDを維持し、R35・R36を追加 |
| 16 | 以下の対応表。旧版レビューと今回の新規レビューを区別 |

## 旧版の18指摘

| ID | 反映先と再確認する条件 |
|---|---|
| RV01・RV02 | 全体の分岐と第1期の状態。G0でPR・受入版の差を再照合 |
| RV03・RV04・RV05 | 環境S1–S2。版固定、単体導入、隔離の実効性を確認 |
| RV06・RV07 | 全体の暫定枠、環境G3。GPUは実演算・勾配・再開を検査 |
| RV08・RV09・RV10 | MLのL0、L2、L4。語彙学習、連続対照、cache比較 |
| RV11・RV12 | V0–V3。未応答を許すprefix、到達性と変異の反例 |
| RV13・RV14 | O2任意、O3–O4。5状態と有効な下界、独立検査 |
| RV15・RV16 | B0–B3の6 run、A0–A4の強制境界と監査 |
| RV17・RV18 | 全体の固定SHA独立レビュー、クリーン再現と保留条件 |

## 今回のレビュー

### 対象と判定

3つの読み取り専用AIレビューを別コンテキストで実施した。初稿・修正版とも、ルートREADMEと計画文書11本のファイル別SHA-256を固定した。

| 版 | ファイル別SHA-256の一覧に対するSHA-256 |
|---|---|
| 初稿 | `424041c192340bdcbc050d4e37a8805692bfe66f59ab53dcb9ac68f92ffaec9b` |
| 修正版 | `ecde0684b582252ccfe3490903dc5d00eff6abe33e6b442f35797917aa12d3d6` |

| 担当観点 | 初回（Critical / High / Medium / Low） | 修正版の残存 |
|---|---|---|
| ML Research、GPU/CUDA、Formal Verification、Optimization、QA | 0 / 2 / 2 / 0 | 0 / 0 / 0 / 0 |
| Security、SRE/DevOps、Software Architect | 0 / 1 / 3 / 0 | 0 / 0 / 0 / 0 |
| Principal Software Engineer、Technical Program Manager、QA | 0 / 1 / 2 / 0 | 0 / 0 / 0 / 0 |
| 合計 | 0 / 4 / 7 / 0 | 0 / 0 / 0 / 0 |

初回確認の所見を受領後、セッション利用制限で初回のターンが終了した。再開後に3人とも修正版のハッシュと修正内容を照合し、担当範囲の全指摘の解消を報告した。今回の実施範囲は独立したAIによる文書レビュー。再レビュー後の差分は、報告と作業記録の追記、および案内と最適化計画の冒頭の推敲。

### 指摘・修正・再確認

| ID・重大度 | 初稿の指摘と影響 | 修正箇所と再確認結果 |
|---|---|---|
| P01 High | pilotとunigramだけでは学習成果の受入が成立してしまう | [MiniLM](plan_minilm_lab.md) L2–L3。100万tokenまたは2時間の初回停止、追加runの予算判断、同一test上の初期重みとの比較を確認。改善なしは受入保留 |
| P02 High | TLC変異とGo回帰が異なる障害を想定し、同じ反例を検出できるか不明 | [形式検証](plan_system_verification.md) V3–V4。書込み前の成功応答とプロセス停止を共通の比較条件とし、正常版と試験用変異の観測差を確認 |
| P03 Medium | 過学習・logits・推論の測定条件が担当者次第 | [MiniLM](plan_minilm_lab.md) L1/L4。小fixture、暫定誤差、context上限、TTFT/TPOT、ウォームアップと試行数を確認 |
| P04 Medium | 丸め誤差の範囲で負の最適性gapを表示し得る | [最適化](plan_optimization_lab.md)。非負gapと異常下界の無効化を確認 |
| P05 High | 再照合後に別の対象や異なるバイト列へ操作できる余地 | [Guard](plan_agent_guard.md) A3。同一排他区間・固定対象・不変バイト列による判定と、競合中の副作用の観測を確認 |
| P06 Medium | 開始不能と再試行で成功率の分母が動く | [Benchmark](plan_agent_benchmark.md) B2–B3。予定3件と開始済み件数の2分母、追加試行の別集計を確認 |
| P07 Medium | クライアント対応の資料上の根拠が不足 | [環境](plan_development_environment.md)。3クライアントの配布経路と実機未確認を表示 |
| P08 Medium | NVIDIA・Claude個別許諾とContext7の認証前提が曖昧 | [環境](plan_development_environment.md)。個別許諾の照合、OAuthと書込の発生、撤去後の残存確認を確認 |
| P09 High | MiniLM正式保留時のO0・G7条件が全体と個別で不一致 | [全体](next_project_plan.md)・[最適化](plan_optimization_lab.md)。正式保留に必要な証跡、承認、再開時の排他とG7判断を照合 |
| P10 Medium | G2の結果を記さずG3に進める書き方になっていた | [全体](next_project_plan.md)。G2の完了・明示保留をG3の開始条件にし、G3不合格時のL0/L1とL2の扱いを確認 |
| P11 Medium | 共同編集・言語VMのMVP判定と統合状況が十分明確でない | [全体](next_project_plan.md)。受入文書・作業ログとマージPRを照合し判定を追記 |

### 残る実行前確認

文書として承認可。次回の実行範囲はG0。G0でFile Syncの最終受入と統合方針、利用可能時間と費用・権限を確定する。G1以降で対象端末・クライアント・ツールの版、進行中のリスクの対策、GPUの実測、学習データの許諾、サービスの契約に応じた実行条件を検証する。各ゲートの証拠と利用者の承認がそろったときに対象工程を開始する。[全体計画](next_project_plan.md)・[リスク台帳](risk_register.md)

## 公開版に対する第三者レビュー

対象は `76fe1b2f9e905bcddcfd677834f90be6fbaf313e`。受領時の判定は条件付き承認・G0着手可。内訳はCritical 0、High 4、Medium 6、Low 2。この記録のEXT-H/M/Lは上記P01–P11やv3.0の指摘とは別の番号。今回、重大度は受領時から変更しない。

| 指摘 | 当初→精査後 | 採否 | 根拠と修正対象 |
|---|---|---|---|
| EXT-H01 | High→High | 採用 | v3.0の14.4節は専用PR、統合後SHA、再現を要求。公開版は必須試験と成果の適用範囲が不明瞭。環境・全体計画で必須条件を固定し、共有変更・端末固有・共有差分なしを分けた |
| EXT-H02 | High→High | 採用 | 有限値だけでは数値差を検出できない。環境・MiniLM計画でCPUとGPUのFP32照合、BF16採用時のGPU内照合、TF32等の設定、更新差分、事前固定した誤差と不合格時の停止を定義。[PyTorch数値精度](https://docs.pytorch.org/docs/2.15/notes/numerical_accuracy.html) |
| EXT-H03 | High→High | 採用 | 終了コードは対象テストの開始・完了を示さない。形式検証・全体計画でJSONの対象イベント、正常・変異の診断、必須IDの欠落・skipの扱いを明記。[Goの出力形式](https://pkg.go.dev/cmd/test2json) |
| EXT-H04 | High→High | 採用 | 試験環境の資格情報不在だけでは、実装者の認証側が生成コードを動かす経路を防げない。Benchmarkで認証、実行、採点を分け、実際のクライアントと模擬秘密で受入。不適合ならG2保留 |
| EXT-M01 | Medium→Medium | 採用 | ローカルHEAD、追跡参照、GitHub HEADに差がある。全体計画・G0指示と作業記録に読み取り照合、完全SHA、既存差分の保存を記載 |
| EXT-M02 | Medium→Medium | 採用 | 公開版にはAI利用手順があるが独力実装の除外が明示されていない。全体計画の共通方針に記載し、個別計画への重複転記を省いた |
| EXT-M03 | Medium→Medium | 採用 | MiniLMには初期重みとの比較がある。測定目的を区別し、unigramは文脈なしの参考指標とした。小規模の再現実験なのでunigram超えは必須にせず、test凍結、汚染時の無効化と再評価を定義 |
| EXT-M04 | Medium→Medium | 採用 | 二値候補数は変数数に対し指数的に増える。最適化計画で列挙をN≤16に制限し、規模別の方式と、時間切れ・欠測・実行不能の違いを記載 |
| EXT-M05 | Medium→Medium | 採用 | 台帳は対策と再試験を記載済みで、実行時に追跡する欄が不足。R01–R36を維持し、受入記録で状態・証跡・承認・適用範囲を追跡する形式を追加 |
| EXT-M06 | Medium→Medium | 採用 | 旧報告では一覧ダイジェストの記載にとどまる。回収できた一覧を付録に記録し、公開版と今回の固定対象を区別する。報告自身の照合は外部の版記録で行う |
| EXT-L01 | Low→Low | 一部採用 | 既存の表・文で追える個別計画は図を重ねない。全体の例外経路と、Benchmarkの認証・実行・採点境界だけを図示 |
| EXT-L02 | Low→Low | 採用 | 元の未ステージ記録は当時の履歴。作業記録にpush SHA・公開範囲・今回の作業基準を追記 |

### 旧版の証跡

前回の初稿と修正版について、残っていたファイル別一覧のSHA-256が既存報告の値と一致した。公開版はGitHub mainの対象コミットと一致し、11本とルートREADMEの公開時点の内容をGitから参照できる。公開時にルートREADMEの案内を最新mainの一覧の末尾へ置いたため、前回の元作業ツリーで取った最終一覧とは同ファイルだけが異なる。[公開コミット](https://github.com/kenobix/Claude_practice/commit/76fe1b2f9e905bcddcfd677834f90be6fbaf313e)

前回の技術修正版から公開版に至る変更は、案内・最適化計画の冒頭の推敲、レビュー報告と作業記録の追記、ルートREADME案内の挿入位置。前回の初稿・修正版に対するレビュー原ログ一式のファイルは確認できていない。今回のレビューは公開コミットと下記の固定対象を使う。

### 修正版の固定と公開版との照合

前回の初稿、修正版、ローカル最終稿、公開コミットのファイル別SHA-256一覧は、今回のレビュー証跡に収録した。今回の候補版は基準コミット、差分、ファイル別一覧を固定する。最終稿は計画本文9本の一覧を末尾に記載し、報告と作業記録を含む11本の一覧を文書外の証跡に残す。これにより報告書自身のハッシュを本文に含めずに全11本を照合できる。公開を別途承認された場合は、公開SHAの対象ファイルを `git show "$PUBLISHED_SHA:$FILE" | sha256sum` で読み、最終一覧と突き合わせる。

### 今回の独立レビューで見つかった指摘

重複指摘は同じ問題として集計した。採点の境界はHigh、MiniLMの再開図はMediumとして扱った。独立レビュー初回の集計はCritical 0、High 1、Medium 4、Low 1。

| ID・重大度 | 指摘・修正 |
|---|---|
| RECHECK-H01 High | 外部採点の図と、実行環境に採点を置く本文が不一致。採点器を外部に置き、公開インターフェースに必要な入力だけを渡す。生成側が自己申告した成功は外部の期待値と独立に検査する |
| RECHECK-M01 Medium | G1の承認経路に試験条件が不足。未承認なら拒否し、承認した範囲でだけ成功する試験を追加 |
| RECHECK-M02 Medium | L2開始条件が数値受入だけに読めた。採用構成でG3.2〜G3.4を再確認し、G3全体の合格を要求 |
| RECHECK-M03 Medium | O4の比較方式数が規模別の定義と不一致。極小は3方式、小・中・任意の大は2方式に統一 |
| RECHECK-M04 Medium | G7からの戻り先がL0に固定され、受入済みの最適化を再実行するように読めた。最初の未完工程へ戻り、依存条件が変わった場合だけ受入を再検証 |
| RECHECK-L01 Low | v3.0の節番号の書式と、シェルのSHAプレースホルダを訂正 |

V4には早期応答を親が観測してから書込み前で停止する順序と、対象の固有診断も明記した。正式な再レビュー結果は末尾に記録する。

### 再レビュー結果と残る検証

3つの独立した読み取り専用AIレビューで、公開版との差分、12件の採否、修正で生じた問題を確認した。候補版ごとの全11本を照合した。初回一覧のSHA-256は `bcfafc2f47bce6089a66c6144579b93b3850e9c7b515928b057e5ce4d1bd0373`、再レビュー版は `8bb301b2934ddb2fc1690942f8324602ed122372697489a71911deaf294feae7`。

| 担当 | 再確認した範囲 | 結果 |
|---|---|---|
| Technical | EXT-H02、H03、M03、M04。G3の全体合格、変異診断、評価版の固定、比較規模 | 担当指摘解消 |
| Security & Infrastructure | EXT-H01、H04、M05、L01。G1の承認試験、実行・採点境界、状態記録、再開図 | 担当指摘解消 |
| Program & Quality | EXT-M01、M02、M05、M06、L01、L02および工程間の整合。旧版一覧と公開コミットの照合 | 担当指摘解消。最終一覧は報告追記後に照合 |

| 指摘 | 最終状態と未確認の範囲 |
|---|---|
| EXT-H01・H02・H03・H04 | 文書上解消。端末での権限・承認、GPU数値、正常版と変異版の実行、採点と認証の隔離は各工程で検証 |
| EXT-M01・M02 | 文書上解消。新規作業の基準SHAと適用範囲は次回G0で記録 |
| EXT-M03・M04 | 文書上解消。実験データ・版・予算を後続工程で確定 |
| EXT-M05 | 文書上解消。実行時の状態は各工程の証跡で更新 |
| EXT-M06・L02 | 文書上解消。旧一覧と公開版を照合し、履歴を追記。今回の修正版の公開は未実施 |
| EXT-L01 | 一部採用で完了。全体・Benchmarkの図を本文と照合。他企画で文章と表から追いにくい境界が生じた場合に図を追加 |
| RECHECK-H01、M01–M04、L01 | 再レビューで解消 |

**計画書の最終承認可。** 受領した12件と今回の再確認で新たに挙がった6件について、未解決のCritical・High・Medium・Lowは各0件。これは文書の判定で、G0以降の実行承認は利用者の別途指示を待つ。最終稿と再レビュー版の差は、下記一覧と報告・作業履歴の追記に限る。

### 再レビュー版と一致する計画本文

| ファイル | SHA-256 |
|---|---|
| [README.md](README.md) | b0165c170bff7cd4a394c2c9bca229478b10812e8cbb882048be030923e8c591 |
| [next_project_plan.md](next_project_plan.md) | a7929b34ce25c9aab268f5e1d662589cf719eec9ab1c9f0638882e4a4f096e72 |
| [plan_agent_benchmark.md](plan_agent_benchmark.md) | 8689cd2af9b846309644a40543a37065c10138bab0b4b4ed6c290b8b3af05d03 |
| [plan_agent_guard.md](plan_agent_guard.md) | 827ec1f888e191f8720178d97326b88ea23aade845a3b119576089bffe3e3e9b |
| [plan_development_environment.md](plan_development_environment.md) | f93708ee649f07f021609acab4ae062f9e2bc159b7af8057cc3f90ad52b3f2a7 |
| [plan_minilm_lab.md](plan_minilm_lab.md) | 0ce3cf0ba1a7eea7e60ace690c939f4fde30a2d8766148f46c19ed63de71568b |
| [plan_optimization_lab.md](plan_optimization_lab.md) | c905859584e45b4b82cd522205e48f29362eba84ed81c6adc06a8a52423142f6 |
| [plan_system_verification.md](plan_system_verification.md) | 9bd662441270d9e24c155d31064df37e1e388e91d0784ce75227517f61ae224b |
| [risk_register.md](risk_register.md) | 1515747e873d2d13882a735da2594a7a4158d3e96f0680e3a926db37c4ceb21e |
