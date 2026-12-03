# MiniLM Lab 作業記録

## 2026-12-03 JST　L0の開始準備

L0の開始準備を完了し、データ利用範囲の承認を依頼した。分割とTokenizerは実装前。全体進捗は実装完了・正式受入ともに0%（L0〜L4の完了工程数0/5、各工程を等価に集計）。準備の完了はこの割合に含めていない。

### 基準と変更

- worktreeは `/home/kenshin/projects/Claude_practice-261202`、ブランチは `feat/minilm-lab`。開始時のHEAD、ローカルmain、ローカルの `origin/main` は `289ec6fe38116d33b6757720fc1d7455aeb6dda5`。ステージ済み、未ステージ、未追跡の差分は各0件。
- 共通Gitディレクトリは `/home/kenshin/projects/Claude_practice/.git`。担当領域の差分を統合担当に引き継ぐ。統合担当の個人名は未提示。
- G0、G1、G3は正式受入済み。G2は正式保留。標準サンドボックスのシェルで当worktreeの初回境界を確認し、共通準備の試験は既存の証跡を再利用した。
- `261202/` にREADME、作業指示、作業・受入記録、データ候補表、Git除外設定、pytest設定、`minilm` パッケージの初期化ファイルを作成した。

### データ・設定・依存

| 項目 | 版とSHA-256 |
|---|---|
| データ・語彙・学習設定 | データ利用範囲の承認待ち。取得・生成・固定前のため、版とSHA-256は未採取 |
| pytest設定 | `pyproject.toml`、`5f9a13d0538458c89cf28cd8f0963aef25624df7060cc82be7187c37b3f38358` |
| G1の固定依存 | `~/.local/share/claude-practice/g1/261202/lock/requirements.lock`、`ad90b2fa585a6a863d4189d4ec2c03dd06d63c196d3afba4f8ef0595410c1502`。lockの47件とインストール済み配布物の版が一致 |
| G1の専用venv | Python 3.12.3、pip 24.0、PyTorch 2.15.0+cu132（CUDAビルド13.2）、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3。wheelのハッシュ照合は[G1の既存証跡](../261130/g1_work_log.md#minilm-lab)を再利用 |

### 試験と利用資源

初回の境界3件、専用venvの版照合、パッケージの読み込み、Git除外設定、文書内のリンクを確認した。試験IDと結果は[受入記録](docs/acceptance.md)に記載。環境照合とpytestの原結果は担当専用の一時領域 `/tmp/claude-practice-261202-l0-4VK1U3en/` の `environment.log` と `project-smoke.log` に保存した。

- CPUはWSLで16論理CPUを認識。専用venvの版照合はOMPとMKLを1スレッド指定し、実時間2.54秒、ユーザーCPU 0.96秒、システムCPU 1.02秒、最大RSS 639,512 KiB。
- WSLのavailableメモリは採取時に約12.2〜12.4 GiB、Swap使用は4 KiB。作業用ファイルシステムの空きは903 GiB。Windows側の別ボリュームは未測定。
- GPU計算ジョブは0件。標準シェルからの機器情報照会はNVMLのアクセス拒否で終了し、この回のGPU利用率とVRAM使用量は未測定。
- 追加支出は0円。初回境界確認の時点から記録・検証まで約4分。初回照合から境界確認前までの時間はこの計測に含まない。

### 残課題と引き継ぎ

[データ候補](docs/data_candidates.md)の候補Aを推奨し、オフラインで作る合成文のローカル学習・評価への利用を依頼した。利用者の回答後に対象と作業枠を記録し、L0のmanifest、重複グループ分割、train専用のTokenizer学習を進める。外部候補を選ぶ場合は公開資料の照合を先に行う。データ権利と評価分離に関するR15・R20は未検証。GPU照合経路はL1で確認する。

差分は `261202/` に限る。Git参照、ステージ、commit、push、PRの操作は統合担当に引き継ぐ。ルートREADMEへの一覧追加も統合担当に依頼する。

## 2026-12-03 JST　L0の実装と技術試験

利用者が候補Aの自作合成文をローカルの学習・評価に使うことを承認した。L0の初回作業枠をCPU作業2時間とし、合成文の生成、重複処理、分割、UTF-8 byte-level BPE、保存・再読込み、Hugging Face Tokenizersとの照合を実行した。GPU学習と公開は個別承認の対象。

実装完了20%（L0〜L4のうち実装と技術試験が終わった工程1/5）。正式受入は0%（0/5）。両方とも各工程を等価に集計した。L0の技術判定は合格。統合担当が確定した対象SHAで独立確認と正式受入を行う。

### 固定データと構成

`synthetic-stories-v1` は第三者の文書、API、外部モデルを使わず、固定seedで2,400原文と60派生文書を生成する。今回の内訳はtrain 1,958、validation 247、test 255。重複グループは2,389件。正規化後の完全一致で30件、5-gram Jaccard 4/5以上で42件、来歴で60件を関連付けた。複数の方法で同じ文書を結ぶことがある。

| 対象 | SHA-256 |
|---|---|
| `configs/l0.json` | `941492e30ca51d979d718e9ce8389d34dc6e62de4c84a40203438cefc8e024d4` |
| コード・テスト・設定のハッシュ一覧 | `fb677857dbeb18a7beb5da970bbd7eafbded15f0124c1cdfbfc10f1e55e54ede` |
| `data/l0-seeds.json` | `30e6bcb2622e7212fbd99f9f832c7fafeb47fbaf20bf8461f07d42ce8ebc6a54` |
| `data/l0-v1/manifest.jsonl` | `773e2904e9c6fe4d34e3512d284b643299d4843172344aeb6c29b8b9d01d3f61` |
| `data/l0-v1/summary.json` | `46093fccd1b3a43f83044fa6d983026a2eb2bfa5e8b111fb0f0485346e9c555a` |
| train JSONL | `b4ca2143363c61e3d72c67511187313c258bcd012a2129137cccb9306c5fb682` |
| validation JSONL | `76eb73a34e0dbbc022d3e9cd79b5a7003416a77f8afac04a8e6d3814ee1644e3` |
| test JSONL | `596d9b571fbec4b4afade4e387bd9c60defded8fa890c04e05a5290f6ffb8dd6` |
| `artifacts/l0-tokenizer-v1.json` | `9212bc52f53e927e1e4c64a09587d49b7eb683f2dfce739b5df5fc10f7e8bb6f` |

G1の固定依存とvenvを引き続き使用した。lockのSHA-256は[開始準備の記録](#データ設定依存)を参照。Unicodeデータベースは15.0.0。Tokenizerの保存形式はv1、語彙上限は4,096、最小pair頻度は2。学習後の語彙は予約ID3件と初期バイト256件を含む1,419件。学習に使った本文は合計478,589 UTF-8バイト。

### 試験・費用・利用資源

- `L0-DATA-REPRO`、`L0-DATA-GROUP`、`L0-TOKENIZER-ROUNDTRIP`、`L0-TOKENIZER-RELOAD`、`L0-TOKENIZER-REFERENCE` は合格。pytestは24件成功。分割間の重複グループ0件、完全一致0件、Jaccard閾値以上の組0件。[受入記録](docs/acceptance.md#l0の技術試験)
- 基準runのCPU実時間と最大RSSはコーパス生成・分割4.80秒と69,540 KiB、Tokenizerの学習・照合1.05秒と30,748 KiB、全split間の照合3.92秒と70,148 KiB。pytestはケースの実行0.12秒、プロセス全体0.35秒。
- WSLは16論理CPU。今回の主な処理はCPUで行い、Hugging Face TokenizersはRayon 1スレッドで比較した。availableメモリは採取時に約12.1〜12.4 GiB、Swap使用は4 KiB。GPU計算ジョブは0件。標準シェルからのGPU利用率とVRAM使用量は未測定。
- L0は11:38:42 JSTに作業を開始し、実装・試験・記録の集計まで約10分。初回境界確認後の準備計測分を合わせて約14分。追加支出0円。
- 原ログとコードのハッシュ一覧は専用一時領域に保存した。主なファイルは `l0-pytest.log`、`l0-final-data.log`、`l0-audit.log`、`l0-tokenizer.log`、`l0-final-tokenizer.log`、`l0-code-SHA256SUMS`。

### 残課題と次の作業

文型に偏りのある合成コーパスなので、効果の解釈はこのデータに限る。類似性の判定は文字5-gramの閾値で定まる。言い換えなど閾値を下回る類似文の検出と、最終testを用いたL3の評価は未検証。train入力の分離はパスと行のsplit検査による。OSによる読取り分離は未検証。

`261202/` の差分を統合担当に引き継ぎ、独立確認用のSHAを確定する。L0受入後は実語彙1,419件を基にL1のモデル構成を固定し、CPU試験から進める。GPU実行経路はL1の照合前に確認する。

## L0の独立レビュー指摘への対応

2026-12-03 JSTに対応した。PR #17のレビュー対象は `7dda114a0b8a503a23679211f3ef6bcf1c75a335`。Critical 0件、High 0件、Medium 1件、Low 1件。今回の対象はMediumの修正と、利用者が受け入れたLowの記録。

- `minilm.training_input.read_approved_training_input` に学習入力の照合をまとめた。[既存の固定SHA-256](#固定データと構成)をコードに記録し、実行設定からは変更できない。trainと同じデータセットのmanifestを照合した後、trainのファイル全体を読み込んで照合する。学習はそのバイト列から抽出した本文を使い、ファイルを開き直さない。照合に失敗すると学習前に停止する。
- 既存の固定venvおよび `configs/l0.json` を使用した。既存24件、追加5件、計29件が成功（0.13秒、skip 0件、終了コード0）。実データでは、承認済みの両ハッシュとtrain 1,958件を確認した。一時領域への出力は既存Tokenizerとバイト単位で一致した。[試験IDと結果](docs/acceptance.md#l0の独立レビュー指摘への対応)
- seed、manifest、summary、3 split、Tokenizerの7件、原ログとコードのハッシュ一覧の8件について、修正前後のSHA-256が一致した。今回の原ログは `/tmp/claude-practice-261202-review-m0frwSMw/` の `pytest.log`、`approved-cli.log`、`preservation.log`。試験はCPUで実行し、プロセス実時間はpytest 0.37秒、CLI 1.00秒。着手確認から記録まで約4分。GPUジョブ0件、追加支出0円。
- Low指摘は利用者が残存リスクとして受け入れた。合成文は共通の文型を持つため、異なる生成器や自然文への一般化は未検証。L3の結果は同じ合成文生成器の分布内での性能として解釈する。

次は、統合担当が修正差分をコミットしたSHAで、固定ハッシュ2件の出典、照合から学習までのデータの受け渡し、追加した5件の回帰試験、既存成果物と証跡の保全を独立再レビューする。L0の正式受入はその確認後に判定する。

## L0の正式受入

2026-12-03 JSTに利用者がPR #17の公開HEADを独立再レビュー済みSHA `2a4181ae77820264af24bc8a486dfa81e391b3fc` と照合し、L0の正式受入を承認した。Critical・High・Mediumは各0件。Low 1件は利用者受入済みで、L3の評価範囲は同じ合成文生成器の分布内とする。L0の承認済みコーパスと語彙をL1で再利用する。

## L1の実装とCPU試験

2026-12-03 JST、L0正式受入済みの `2a4181ae77820264af24bc8a486dfa81e391b3fc` から `feat/minilm-lab` のL1に着手した。対象worktreeは `/home/kenshin/projects/Claude_practice-261202`、開始時の差分は0件。PR #17は継続開発用Draft。1201の統合に伴うmainの取込みは統合担当の作業範囲とした。

L1のモデル実装と必須CPU試験が完了した。全5工程を等価に数えると、実装は40%（L0・L1の2/5）、正式受入は20%（L0の1/5）。L1のGPU照合と正式受入は別に判定する。

### 実装と固定条件

学習可能な絶対位置埋込み、因果マスク付きのmulti-head self-attention、前置LayerNorm、残差、GELU MLP、最終LayerNorm、入力埋込みと重みを共有する出力射影を実装した。損失は有効な次tokenの負の対数尤度の総和と件数を返す。paddingの位置は分母から除く。

| 対象 | 固定値・SHA-256 |
|---|---|
| `configs/l1.json` | FP32、語彙1,419、6層、幅256、4 heads、FFN幅1,024、context 256。SHA-256 `0d0cb4c2bba51f4b2fd2bcb5b82c2b9cdf9cb79d0b0cf6a911922a86fb1cf0ae` |
| CPU試験 | seed `261202`、8系列×16 token、AdamW学習率 `0.003`、32更新。固定ID列のSHA-256 `12ea031b59b8bd520f37955e22080478d338e110ae86db7cd6abe5c1038afb9d` |
| データとTokenizer | [L0の固定SHA-256](#固定データと構成)を再利用。来歴確認済みのtrainと固定ハッシュを照合したTokenizerからCPU試験のID列を作成 |
| コードと試験のハッシュ一覧 | `L1-SHA256SUMS` のSHA-256 `44748a4bb2191dacb59f575b666ab973f816f7908fbe7724354345e9e86db9e3` |
| 依存 | G1専用venv、Python 3.12.3、PyTorch `2.15.0+cu132`、pytest 9.2.0。固定lock SHA-256 `ad90b2fa585a6a863d4189d4ec2c03dd06d63c196d3afba4f8ef0595410c1502` |

### 試験、資源と残課題

- CPU試験9件、Tokenizer回帰19件の計28件合格、skip 0件。平均train lossは7.429333から2.569607（初期値の34.59%）に低下し、実パラメータ数は5,167,872だった。[試験IDと結果](docs/acceptance.md#l1のcpu試験)
- 合成IDによるGPU照合スクリプトを用意した。CPUで比較処理を実行し、78テンソルの一致と負例の検出を確認。標準サンドボックスのNVML照会は終了コード255でGPUアクセスを拒否された。GPU照合に限る単発承認を依頼した。[照合手順](docs/l1_gpu.md)
- CPU試験はOMP・MKL各2スレッドで実行。pytestの実時間は5.62秒、最大RSSは903,704 KiB。WSLのavailableメモリは採取時約12.4〜12.7 GiB、Swap使用は4 KiB。着手確認からCPU試験と記録まで約8分、追加支出は0円。この時点のGPU計算は0件。
- 原ログは担当専用の一時領域 `/tmp/claude-practice-261202-l1-8A1cKBi6/` に保存した。CPU試験は `l1-pytest.log`、照合スクリプトのCPU試験は `l1-gpu-harness-cpu.json` に記録した。

## L1のGPU照合

2026-12-03 JST、標準サンドボックスでGPU照会を拒否された後、利用者から単発承認を得て `tools/l1_gpu_check.py` を専用venvで1回実行した。承認範囲はRTX 5070 Tiで合成IDのFP32 forward・backwardを実行する90秒以内のコマンド。数値の照合には固定のモデル設定を使い、GPU側の結果を標準サンドボックスのシェルで保存した。[GPU照合手順](docs/l1_gpu.md)

`L1-GPU-FP32` は合格、終了コード0。比較した78テンソルすべてが固定許容差内だった。原ログ `l1-gpu-fp32.jsonl` のSHA-256は `5dd960169dd423904e9e85b63b45793293591c6acb137eabb37b80129ca39ebe`。CPUと同じ一時領域に保存した。着手確認からGPU結果記録まで約9分、追加支出0円。[数値差と資源の実測](docs/acceptance.md#l1のgpu照合)

L1はCPU・GPUともに技術合格。統合担当に証跡と差分を引き継ぎ、確定SHAで独立確認を行う。次の利用者承認はL1の正式受入。採用構成でのG3.2〜G3.4再確認、L2の個別学習枠の承認は別途必要。
