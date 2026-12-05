# 第2期開発計画

第2期の主力である261201 System Verification Labと261202 MiniLM Labを、共通工程の後にGit worktreeで並列開発する。G0の受入、第2期計画のレビュー・承認・main統合、共通G1の受入、G2の正式保留記録、共通G3の合否記録の順に進める。G0は受入済み、G1は改定基準で受入済み、G2は正式保留、G3は正式受入済み。共通準備をmainへ統合した完全SHAから、承認後にV0・L0を開始する。G3が不合格でもV0とL0・L1のCPU範囲は実施できる。第1期の受入と第2期の実行承認は別に記録する。

最適化は両企画の受入または承認済み正式保留後に別途判断する。G7へ進むにはO4の受入、検査済み結果、比較表が必要となる。主力に正式保留があれば、G7ではその再開または今回の終了だけを判断する。Agent GuardにはG7での別途採択が必要となる。

2026年12月4日に利用者が261201 System Verification Labと261202 MiniLM Labの正式受入、PR #18・#17のmain統合を確認し、[Optimization Lab（現在の配置先は `261205`）](../261205/)の着手を承認した。着手時の基準はPR #19統合後の `bc5a13351cf3a37f9a802d573368accacf90e7c4`。着手時はO0の技術検証と独立レビューへの引継ぎまでを対象とした。

## 現在の進捗

| 企画・工程 | 状態 |
| --- | --- |
| G0・G1・G3 | 正式受入済み。G1は改定基準を適用。 [共通準備の記録](work_log.md#g3の正式受入2026-12-03) |
| G2 Agent Benchmark | 正式保留。 [保留記録](work_log.md#g2-agent-benchmarkの正式保留2026-12-03) |
| System Verification Lab | 正式受入・main統合済み。 [PR #18](https://github.com/kenobix/Claude_practice/pull/18) |
| MiniLM Lab | 正式受入・main統合済み。 [PR #17](https://github.com/kenobix/Claude_practice/pull/17) |
| Optimization Lab | O0・O1・O3・O4を正式受入し、main統合済み。O2は承認済み省略。 [PR #20](https://github.com/kenobix/Claude_practice/pull/20) |
| G7 | 正式受入・main統合済み。 [G7評価書](g7_evaluation.md)・[正式受入と採否判断のPR #22](https://github.com/kenobix/Claude_practice/pull/22) |
| 発展企画 | 今回採択なし。Agent Guard、GPU一演算の最適化、既存Labの評価拡張を見送った。 [再検討条件](g7_evaluation.md#開始可否を左右する証拠) |
| 第2期 | 2026年12月4日（JST）に終了を決定。E「第2期開発終了・既存成果の整理」を採択した。 |
| 成果整理 | 正式受入済み。 [正式受入記録（PR #23）](https://github.com/kenobix/Claude_practice/pull/23)・[3企画の代表例](#成果の説明と再現) |

## 成果の説明と再現

就職活動では、以下の代表例から設計判断とその根拠を説明できる。設計・実装・試験・レビューへのAIの利用と、利用者が行った着手・正式受入の判断を区別する。 [AIの利用と受入方針](next_project_plan.md#ai開発と品質公開)

### System Verification LabのGo回帰試験

- 単一writerのKVエンジンで成功応答済みの更新が復旧する条件を検証した。親の応答列と復旧したレコード列を別々に追う有限モデルを使い、正常版と早期応答を加えた試験専用変異版を同じ停止点で比べた。 [遷移の設計](../261201/docs/design.md)・[反例とGoの対応](../261201/docs/mapping.md#v4で再現した反例)
- 固定例の再生が途中で留まる問題には、例用の仕様に弱公平性を追加した。V4のGo回帰では正常版が合格し、早期応答した変異版は応答済み通番の欠落で失敗した。 [初回の反例と対策](../261201/docs/acceptance.md#v1-モデルと期待例)・[V4の実測値と条件](../261201/docs/acceptance.md#v4-固定dbの正常版と変異版)
- 正式受入HEADは `f994ee9afe4de82f84114e0e469f509a2ad43f98`。 [PR #18](https://github.com/kenobix/Claude_practice/pull/18)・[固定DBと実行環境の準備](../261201/docs/reproduction.md)・[V4の再現手順](../261201/docs/reproduction.md#v4-固定dbでの反例の再現)・[保証範囲と判定器の制約](../261201/docs/acceptance.md#残存リスクと正式受入)・[反例を回帰に結びつける方法](../docs/engineering/formal-verification.md#モデルを実装の回帰に結びつける)

### MiniLM LabのCPU推論とKV Cache

- 合成文とByte BPEを使い、小規模なDecoder-only言語モデルを初期重みから学習して生成までを検証した。L4では計算済みのKeyとValueを再利用し、文脈全体を毎回処理する参照実装と生成結果・性能を比べた。 [モデルと各工程の成果](../261202/docs/acceptance.md#限定再レビューへの引継ぎ)・[生成・キャッシュの設計](../261202/docs/l4_inference.md#生成と停止)・[数値と生成IDの照合](../261202/docs/l4_inference.md#数値照合)
- 学習側ではcheckpoint確定時に旧世代が失われる問題を、変更しない世代ファイルと原子的に切り替えるマニフェストで対処した。推論の実測はCPU FP32で、入力長とbatchをそろえたキャッシュ有無の比較を参照できる。 [保存の問題と対策](../261202/docs/acceptance.md#l2独立レビューへの対応)・[計測条件](../261202/docs/l4_inference.md#cpu推論性能測定の実行条件)・[CPU計測結果](../261202/docs/l4_inference.md#cpu性能)
- 正式受入HEADは `94f021b3b48206062df9030ee08a3ff117c2d689`。受入版を使う場合は再現手順のチェックアウト先をこのSHAに置き換え、配置・測定の手順へ進む。手順に記載された `d8c54c6` は測定時のコミットで、受入HEADまでに変わったのは文書だけ。 [PR #17](https://github.com/kenobix/Claude_practice/pull/17)・[測定時から正式受入までの差分](https://github.com/kenobix/Claude_practice/compare/d8c54c683b3cd8e746e3db604706b1c9dded3385...94f021b3b48206062df9030ee08a3ff117c2d689)・[L4の再現手順](../261202/docs/l4_inference.md#再現手順)
- 公開資料からはコード、手順、集計結果を確認できる。L4の性能測定には承認済みのローカル保管物（Tokenizer、1,345更新のcheckpoint、L3凍結条件）が必要。コーパス、重み、原ログなどの公開や外部送信には別の承認が要る。 [ローカル成果物の配置と公開条件](../261202/docs/l4_inference.md#ローカル成果物の配置)・[保証範囲・GPU未測定など](../261202/docs/acceptance.md#保証範囲と未検証事項)・[推論の正しさと性能計測](../docs/engineering/ml-engineering.md#推論の正しさと性能計測)

### Optimization Labの再求解

- 必要人数と勤務条件を満たし、希望休の違反重みが最小になる割当を求めた。制約に違反する割当や目的値の誤りを防ぐため、求解器の出力を元入力から独立に検査する。総当たり、貪欲法、CP-SATを同一入力で比べ、実行可能性と最適性、期限の違いを確認した。 [問題と独立検査器](../261205/docs/input-and-checker.md)・[探索法の適用範囲](../docs/engineering/optimization-engineering.md#探索方法と適用範囲を決める)・[実測比較と条件](../261205/docs/o4-results.md#同一入力の比較)
- O4のレビューで、違反解を内部で検出した場合の比較出力と、外部期限・下界の扱いを修正した。再求解では勤務可能枠を一つ減らし、新しい最適値と旧解の拒否を確認した。 [指摘と対策](../261205/work_log.md#o3の正式受入とo4の実装)・[再求解の入力・結果](../261205/docs/o4-results.md#勤務不能枠を追加した再求解)
- 正式受入HEADは `90e2246ed28234c39d5b608eeee271ca6886402d`。実測は合成入力で、任意の大規模計測と実運用への適合性は未確認。 [PR #20](https://github.com/kenobix/Claude_practice/pull/20)・[O4の再現手順](../261205/README.md#o4を試す)・[比較と解の再検査](../docs/engineering/optimization-engineering.md#公平に比較し変更後に再検査する)

## 計画と記録

| 文書 | 読む目的 |
|---|---|
| [全体計画](next_project_plan.md) | 第1期の終了点、採否、開発順、共通予算、承認 |
| [開発環境](plan_development_environment.md) | スキル・ツールの調査版、導入区分、GPU予備試験 |
| [形式検証](plan_system_verification.md) | DBの応答境界、有限探索、反例からの回帰 |
| [MiniLM](plan_minilm_lab.md) | データ、学習・保存、評価、推論と計算量 |
| [最適化](plan_optimization_lab.md) | 勤務シフトの制約、独立検査、厳密解との比較 |
| [Agent Benchmark](plan_agent_benchmark.md) | G2で正式保留を記録。B0は保留解除と別途開始承認後に適用 |
| [Agent Guard](plan_agent_guard.md) | 隔離、承認・実行の順序、監査障害からの復旧と再検討条件 |
| [リスク台帳](risk_register.md) | 工程別の検知・停止・再開条件 |
| [過去のレビュー報告](review_report.md) | 対象は並列化前の[基準mainの計画](https://github.com/kenobix/Claude_practice/tree/f3c3bbdf76c1be6493f3d935cbac77dfd5889514/261130)。並列化後の計画は対象外 |
| [作業記録](work_log.md) | 調査版、情報源、G0〜G3の判断と証跡 |
| [並列開発の開始手順](g1_environment_runbook.md#共通準備の統合後に並列開発を始める) | 当時の共通開始SHA、worktree、企画別の固定プロンプト |

背景は[第1期計画](../261014/README.md)と[共通技術資料](https://github.com/kenobix/Claude_practice/tree/f3c3bbdf76c1be6493f3d935cbac77dfd5889514/docs/engineering)を参照する。

## 並列開発の作業境界

| プロジェクト | ブランチ | worktree | 書き込み範囲 |
|---|---|---|---|
| 261201 System Verification Lab | `feat/system-verification` | `~/projects/Claude_practice-261201` | `261201/` |
| 261202 MiniLM Lab | `feat/minilm-lab` | `~/projects/Claude_practice-261202` | `261202/` |

共通環境の整備とG3は両企画で共有し、プロジェクト固有の依存環境は分ける。通常開発ではVS Code Remote WSLとCodex標準サンドボックスを使う。メインウィンドウで共通計画・進捗・Git統合を扱い、各企画は専用worktreeを別々のウィンドウで開き、独立したCodexセッションで進める。強制隔離が必要な作業は、該当工程の開始前に境界を検証する。 [運用・復旧手順](g1_environment_runbook.md#実運用と後続工程)

ルートREADME、共通スキル、共通技術資料、261130の計画書の変更は、担当を1人決めて共通変更用のPRで扱う。DBエンジンの変異・回帰試験は専用の試験用checkoutで行う。GPUジョブは同時に最大1件とする。
