# Optimization Lab 作業記録

## 2026-12-04 JSTの着手

利用者が261201 System Verification Labと261202 MiniLM Labの正式受入、および共通技術資料・Skillsの統合を確認し、Optimization Labの着手を承認した。初回枠は30分、CPUでO0の実装と技術検証まで。基準のローカル `main` と追跡参照 `origin/main` は `bc5a13351cf3a37f9a802d573368accacf90e7c4`。ローカル履歴でPR #16・#17・#18・#19のマージを照合した。両企画の正式受入は利用者の確認に基づく。統合済み企画内の受入文書はレビュー引継ぎ時の記載を含む。 [261130の計画](../261130/plan_optimization_lab.md)・[PR #17](https://github.com/kenobix/Claude_practice/pull/17)・[PR #18](https://github.com/kenobix/Claude_practice/pull/18)・[PR #19](https://github.com/kenobix/Claude_practice/pull/19)

PR #16のG1とG3の受入記録、PR #19の環境再利用手順を参照した。Pythonは3.12.3。OS側の `python3` にpytestは入っておらず、G1で検証済みの専用venvからpytest 9.2.0を使った。両PythonでOR-Toolsを検出しなかった。O0の実行時依存は標準ライブラリのみ。環境は変更しておらず、G1・G3や両企画の試験は再実行していない。リモートサーバー上の最新SHAの確認は通常WSLでの引継ぎ時に行う。 [G1の依存と証跡](../261130/g1_work_log.md)・[G3の正式受入](../261130/work_log.md#g3の正式受入2026-12-03)・[環境の再利用](../docs/engineering/environment-and-operations.md#検証済み環境の再利用と着手確認)

予定ブランチは `feat/optimization-lab`、worktreeは `/home/kenshin/projects/Claude_practice-261204-optimization`。現セッションはGitの共通領域とworktreeの親ディレクトリに書き込めないため、両方とも作成せず、一時領域で差分と試験証跡を保全した。既存のmainと261201・261202・261204のworktreeの状態を読み取りで照合した。

## 適用したSkillsと検証範囲

3つのSkillは、利用者と `AGENTS.md` の明示指定に従って参照した。Skill一覧への表示は確認した。自動選択を示す記録は未確認。各 `SKILL.md` と、以下に示すリポジトリ内の参照先を読んだ。

| Skill | 参照先と適用 |
| --- | --- |
| engineering-workflow | [開発の進め方](../docs/engineering/development-workflow.md#変更に応じた検証範囲)と[環境の再利用](../docs/engineering/environment-and-operations.md#検証済み環境の再利用と着手確認)を参照。文書と索引は軽量、入力形式と境界は標準、独立検査器の正しさと整数積和の境界は厳格。技術判定と独立レビュー、正式受入を分けて記録した。 |
| reliability-testing | [状態遷移と観測点](../docs/engineering/testing-and-reliability.md#状態遷移と観測点)と[期待値の根拠](../docs/engineering/testing-and-reliability.md#期待値の根拠と検証範囲)を参照。入力と期待値を固定し、負例と独立の手計算式で検査器を照合した。 |
| yomiyasu | [日本語技術文書の手順](../docs/engineering/japanese-writing.md)を参照。新規文書と索引の変更箇所を対象に、表現を読み直し、技術条件は別に実装・試験と照合した。 |

`AGENTS.md`、261130のREADME・全体計画・最適化計画、作業記録とリスク台帳の関連箇所、共通技術資料の索引を参照した。R28の対策として割当を独立に検査し、R36の対策としてO0の整数範囲を検証した。CP-SATでの整数範囲や終了状態の扱いは後続工程で確認する。 [リスク台帳](../261130/risk_register.md)

## O0の技術検証と引継ぎ

| 確認項目 | 証拠 |
| --- | --- |
| 手計算例 | 必要人数1、Aの重み2、Bは0。AとBの単独割当はそれぞれ目的値2と0。重みを同じにした例では両方の割当が目的値0。 |
| 必須制約 | 必要人数の不足・超過、勤務不能、同日2枠、期間内上限超過が、対応する違反コードになる。完全に同じ割当を繰り返した場合も違反になる。 |
| 型・参照・範囲 | 不正JSON、重複、未知参照、型違い、負数、符号付き64ビット整数の上限前後を確認。勤務時間を分で足し、希望休の違反重みを整数で足す。 |
| 独立した照合 | 2人・2日・計3枠の割当64通りで、手計算式による違反種別ごとの件数と目的値に一致。問題の配列・項目順を逆にしても同じ結果。別枠の対照では制約や整数の処理を1箇所ずつ外した8変異で、対応する試験が計9件失敗した。 |
| 追試 | README掲載の `pytest` コマンドで70件成功、失敗0件、スキップ0件。変異試験の期待した失敗はこの集計外。 |

O0は技術合格。独立レビューには、基準main、差分の指紋、試験ログ、[O0の入力契約](docs/input-and-checker.md)を渡す。レビュー担当は確定したコミットで差分が保存版と一致することを確かめ、手計算例、4制約の負例、重複行の扱い、整数範囲を追試する。検査器の依存先は標準ライブラリと入力検証であり、求解器の出力値を受け取らないことも確認する。

O1はO0の独立レビューと利用者の正式受入・移行承認待ち。O2はO1を実測した後に要否を判断する。O3・O4は未着手。求解器の最適性、CP-SATのモデルと整数範囲、終了状態、性能、再求解は後続工程で検証する。追加支出は0円。
