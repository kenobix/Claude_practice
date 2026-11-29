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
