# Agent Benchmark Lab 開発計画

G2は任意の予備評価。2エージェントが同じ3課題を終えるまでの結果と費用を記録し、反復評価に投資する価値を判断する。第1期CI Runnerのfixture実行・期限・結果保存を参考にする。既存workerは管理された固定fixtureを実行する設計なので、生成された任意の差分をそのまま渡さない。[CI Runner設計](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261117/ci_runner/docs/design.md)

## 予備評価の手順

| 工程 | ファイル・予定コマンド | 条件・期待結果 |
|---|---|---|
| B0 条件固定 | G1合格後、tasks/{bug,feature,refactor}/ に固定SHAと指示、configs/pilot.json にクライアント・モデル版・推論設定・利用ツール・制限を記録。`python -m bench.validate configs/pilot.json` | 契約上利用できる2条件、同じ3課題と採点基準を確定。非公開評価用テストは別保管。認証・モデル差で同条件にできない要素は比較表へ |
| B1 採点器 | verifier/ に隠し試験、fixtures/ に未修正と正解例。`pytest -q tests/test_verifier.py` | 課題ごとに未修正が不合格、正解例が合格。リファクタは既存挙動の保存に加え、要求した構造の検査を用意 |
| B2 実行 | runner/ で条件ごとに新規環境・新規会話を開始。`python -m bench.run --config configs/pilot.json` または同じ台本で手動実行。課題順を条件間で入れ替え、開始状態と指示を固定 | 最大6 run。1件30分、追加再試行は別承認し別表に記録。時間切れ・利用制限・開始不能も理由とともに全件保存。評価テストと他条件の履歴は実装者から読めない |
| B3 集計 | 集めたpatchを秘密なしの別環境に適用し、外部の採点器で試験。`python -m bench.report runs/` | 課題×条件の6セルを表示。完遂率（成功件数÷予定3件、開始不能を含む）と開始済み成功率（成功件数÷開始済み件数、0件なら欠測）、所要秒、追加介入回数、使用量・実支出と欠測、終了理由、テスト結果を示す。課題別の差を原記録で追える |

各行は前行合格で開始。run JSONに task_id、base_sha、prompt_hash、agent/model、tools、environment_digest、start/end、exit、test_result、costと通貨、interventions、patch_hash を保存する。認証値・会話全文・隠し試験は公開しない。課金額不明はnull、既存契約内と実費0円の測定を区別する。採点テスト改変、差分適用失敗、採点隔離不良を注入し、不正な成功を拒否する。汚染時はその組の比較を無効にし、別課題・新規環境での再実施は別承認とする。

## ツール・予算・判断

[Harbor](https://docs.harborframework.com/) はタスク・環境・verifierを繰り返し配布する段階で検討し、[Promptfoo](https://github.com/promptfoo/promptfoo) は固定応答の比較が必要な場合に使う。6 runでは手動台本と独立したテストコマンドを基本にする。サービスごとにG2開始日に契約種別、API/対話操作の許容範囲、認証隔離、送信データを確認する。自動実行条件を確認できなければ、許可された手動経路を使うかG2を保留する。候補の個人利用とAPIでは適用される契約が異なるため、利用する経路の規約版と確認結果を記録する。[OpenAI利用規約](https://openai.com/policies/terms-of-use/)・[OpenAI事業者向け規約](https://openai.com/policies/business-terms/)・[Anthropic個人向け規約](https://www.anthropic.com/legal/consumer-terms)・[Anthropic商用規約](https://www.anthropic.com/legal/commercial-terms)

予備8時間（全体15〜35時間案の内数）。認証済みクライアントは専用の作業環境で使い、評価環境に秘密・ホストsocketを渡さない。時間切れ時にはプロセス停止、結果回収、環境廃棄を確認する。予備評価の成果は条件表・判定表・失敗例1件。別のQAが固定版の採点器で再集計する。小標本は順位付けに使わない。継続需要があり、費用・隔離・規約を満たす場合だけG7で拡張を検討する。G2を省略してもG3へ進める。[R31・R34](risk_register.md)
