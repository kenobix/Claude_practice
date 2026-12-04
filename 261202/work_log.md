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

## L1の正式受入

2026-12-03 JST、利用者が独立レビュー済みHEAD `210735cb7d2d1b43b5c69feccf98688034e6a24a` のL1を正式受入した。Critical・High・Mediumは各0件。Low 1件は、GPU単発承認の原証跡不足を残存リスクとして受け入れた。実際に付与された権限の詳細と失効は未確認として残す。正式受入済みのモデル設定とL0・L1の証跡を引き継ぐ。[受入記録](docs/acceptance.md#l1の正式受入)

## L2開始前の再確認準備

2026-12-03 JST、`feat/minilm-lab` のHEADがL1受入SHA `210735cb7d2d1b43b5c69feccf98688034e6a24a` と一致し、開始時の差分は0件だった。全5工程を等価に数えた完了工程と正式受入はそれぞれ40%（L0・L1の2/5）。今回はL2開始前の準備。

- 採用モデルのFP32学習、AdamW、ExponentialLR、token数で重み付けする勾配蓄積、固定入力の供給、validation、停止・再開を実装した。checkpointはモデル、optimizer、scheduler、有効token累計、サンプル位置、CPU/CUDA乱数と固定入力の識別情報を保持する。候補を一時保存・検証してから原子的に確定し、前版を残す。GPU側と標準シェルの保存担当はFIFOで受け渡す。
- 設定は系列長128、microbatch 4、勾配蓄積2、実効8系列。trainは182,002有効token/周で100万token相当は約5.49周。試験で保存したcheckpointは62,108,317バイト。GPUで定常速度と、評価・保存の所要時間を測ってから本学習の時間を見積もる。[採用設定と予算](docs/l2_recheck.md#採用設定と予算)
- CPU試験12件と、採用モデルを使った標準シェルのFIFO対照runが成功した。G3.2の比較と負例、G3.3の計測経路、G3.4の連続・中断再開、前版保全を確認。GPU側の再確認は未実行。[試験IDと結果](docs/acceptance.md#l2開始前の再確認準備)

| 証跡 | SHA-256 |
|---|---|
| `configs/pilot.json` | `4bfb618d6fd4bbdfca78637c7f63c60274d88780214afa82b55ab79a616e712c` |
| コード・設定・試験の `L2-SHA256SUMS` | `f32d581e58e32caf5fd6e9a5b7e2bbdb0febd41601b160aab5b6bbf346b885e4` |
| `l2-verified-cpu.jsonl` | `b48d69a3203ee1a8a33764902cb6c2b0d049770d184eb95b4f202a0502e8f309` |

G1の固定venvと同じlockを使用。lock SHA-256は `ad90b2fa585a6a863d4189d4ec2c03dd06d63c196d3afba4f8ef0595410c1502`。採用モデル設定、manifest・train・validation・Tokenizerの固定ハッシュは[L0・L1の記録](#固定データと構成)およびCPU原ログに記載した。原ログ、CPUの再開用checkpoint、既存成果物7件・証跡15件の保全照合は `/tmp/claude-practice-261202-l2-prep-98BIcCn7/` に保存した。保全照合は全件一致。

CPU試験プロセスは実時間2.96秒、採用モデルのCPU対照runは10.64秒、最大RSS 1,528,780 KiB。各プロセスのOMP・MKLは2スレッド。採取時のWSL availableメモリは約12.9〜13.2 GiB、Swap使用は4 KiB。空きはWSL約905 GiB、Windows約1,409 GiB。GPUジョブ0件、追加支出0円。着手確認から記録まで約13分。

次は利用者がGPU再確認1回のコマンド、終了猶予を含む7分の上限、固定入力の読取り、専用FIFOへの受け渡しを単発承認する。G3.2〜G3.4の結果を確認してからL2の個別学習枠を判定する。[承認対象とコマンド](docs/l2_recheck.md#gpu再確認の単発承認)

## G3.2〜G3.4のGPU再確認

2026-12-03 JSTに利用者が、合成IDの数値照合、採用データでの定常5分計測、停止・再開対照に限り、RTX 5070 Ti 1台での単発GPU実行を承認した。承認範囲は固定venv・採用コード・承認済み入力の読取りと専用FIFOへの受け渡し。保存担当は標準サンドボックスで起動した。ベースHEADは `210735cb7d2d1b43b5c69feccf98688034e6a24a`。既存のL2準備ハッシュ一覧と採用入力の照合は一致した。

- 実行は `tools/l2_recheck.py --gpu --endpoint /tmp/claude-practice-261202-l2-gpu-OJ3RMhX3` の1回。外側の時間上限は `timeout --kill-after=5s 415s`。開始は `2026-12-03T17:24:58.298147183+09:00`、終了は `2026-12-03T17:25:05.286636983+09:00`、経過6.98秒、終了コード1。追加支出0円。
- G3.2のGPU FP32損失計算が決定論モードで拒否された。エラーは `nll_loss2d_forward_out_cuda_template does not have a deterministic implementation`。G3.2は不合格、G3.3・G3.4は未実施。CPU/GPUの数値比較、定常tokens/s、GPUでの評価・保存・復元時間は取得前に停止した。保存担当を標準シェルで停止し、GPU checkpointが0件であることを確認した。
- 証跡は専用一時領域 `/tmp/claude-practice-261202-l2-gpu-OJ3RMhX3/` に保存した。`approval.txt` は利用者の承認範囲と単発実行の操作記録、`gpu-command.sh` は環境変数と時間計測を含む実コマンド、`gpu-run.log` は時刻・終了コード・資源観測・エラーを含む原ログ。`tool-result.json` は実行ツールの結果。`EVIDENCE-SHA256SUMS` のSHA-256は `58c133bdb102b6e2c2775bcf853bca57427b0bcdcc301b07ed638cc8d31a11ae`。
- 標準サンドボックス外での実行を1回要求し、そのコマンドが実行されたことを記録した。実行基盤側の承認操作原本、実効権限の完全な内訳、承認失効の独立証跡は取得できなかった。機器全体のVRAM・温度・電力とWSLメモリの数値はpreflightの1点。[観測値と判定](docs/acceptance.md#g32g34のgpu再確認結果)

次は決定論モードを維持したCUDA損失計算の修正と数値の同等性確認が必要。修正後のGPU再確認には改めて単発承認を得る。候補のFP32設定とL2の上限100万token・2時間は維持し、採用構成での実測に基づく予算を確認してからL2本学習の個別承認を求める。

## CUDA損失演算の修正と再確認準備

2026-12-03 JST、`feat/minilm-lab` のL1正式受入SHA `210735cb7d2d1b43b5c69feccf98688034e6a24a` と既存のL2準備差分から再開した。全5工程を等価に数えた完了工程と正式受入率はそれぞれ40%（L0・L1の2/5）。現在はL2開始前のGPU再確認準備。

- 損失を `log_softmax` と `gather` による有効位置の負の対数尤度に変更した。対象外のlogitsは先にマスクし、その勾配は0になる。有効予測数での除算、分母0の拒否、勾配蓄積時のtoken数による重み付けを維持した。モデル構成、FP32設定、AdamW、scheduler、pilot設定は同じ。前回失敗したCUDA経路を先に確認する検査を `tools/l2_recheck.py` に追加した。
- G1専用venvの決定論モードでCPU回帰57件が合格した。採用モデルの1更新は旧実装と平均損失が一致し、logitsの勾配と全パラメータの勾配・更新後の重みが固定許容差内だった。採用モデルのCPU再確認では更新順・状態の完全一致、異常時の前版保全、固定入力の照合を確認した。FIFO読取りは0.142秒、復元処理は0.019秒。次のGPU試験もこの2区間を計測する。[試験ID・誤差・判定](docs/acceptance.md#cuda損失演算の修正とcpu再検証)
- L0の固定データ・Tokenizerなど7件、L0・L1の既存証跡15件、前回GPUの証跡8件をSHA-256で照合した。前回GPUの不合格ログと承認記録は元の専用一時領域に保全した。既存checkpointの保存形式は同じ。今回の再現性は修正版での連続・中断再開を対象に確認した。
- 着手確認からCPU対照の完了までは約3分。CPUプロセスの実経過時間はpytestが7.61秒、採用モデルの対照runが11.42秒。OMP・MKL各2スレッド。最大RSSは順に970,428 KiBと1,516,408 KiB。WSL availableメモリは採取時12.25〜13.14 GiB、Swap使用4 KiB。GPU実行0件、追加支出0円。

| 版・証跡 | SHA-256 |
|---|---|
| G1の固定依存lock（Python 3.12.3、PyTorch `2.15.0+cu132`、pytest 9.2.0） | `ad90b2fa585a6a863d4189d4ec2c03dd06d63c196d3afba4f8ef0595410c1502` |
| `L2-LOSS-SHA256SUMS`（修正版コード・設定・試験） | `15b2fdf5648cb993f8cd9f8069b3156a613d7685e10286a70fd37c8a6fd1e149` |
| `cpu-pytest.log` | `fe84f7f7ef2301c8aebeafa049f454e1c08bc3a8c604c319c27338f9e160174c` |
| `cpu-recheck.jsonl` | `60c0f92244cb9f82c2b868f16e2d75ce9bd940fe96cd686e4079d18446a54324` |

今回の証跡は `/tmp/claude-practice-261202-l2-loss-bfo8HEJL/` に保存した。次はRTX 5070 Ti 1台、定常5分、終了猶予込み7分のGPU再確認に単発承認が必要。修正版のCUDA数値、GPU速度と資源、CUDA乱数を含む再開は未確認。本学習の予算はGPU実測後に算出する。L2本学習には別途承認が必要。[GPUコマンドと権限範囲](docs/l2_recheck.md#gpu再確認の単発承認)

## 修正版のGPU再確認

2026-12-03 JST、`feat/minilm-lab` のHEAD `210735cb7d2d1b43b5c69feccf98688034e6a24a` と修正版コードのハッシュ一覧を照合した。完了工程と正式受入は全5工程中2工程（L0・L1）で40%。今回はL2開始前の採用構成のGPU再確認を完了した。

- 利用者が `tools/l2_recheck.py --gpu --endpoint <専用一時領域>` のGPU実行1回を承認した。RTX 5070 Ti 1台、定常計測5分、終了猶予込み7分。固定venv、採用コード、承認済みmanifest・train・validation・Tokenizerの読取りと専用FIFOへの受け渡しを対象とした。標準サンドボックスで保存担当を起動し、GPU側コマンドを単発で実行した。
- 開始 `2026-12-03T17:51:49.161558344+09:00`、終了 `2026-12-03T17:57:14.319381193+09:00`。GPU側コマンドの実時間325.15秒、終了コード0。終了後に保存担当を停止し、2世代のcheckpointをハッシュ照合した。追加支出は0円。着手からGPU終了までは約6分。
- `G3.2-loss-kernel`、`G3.2-adopted`、`G3.3-adopted`、`G3.4-adopted` はすべて合格。実測13,009.68有効token/秒。CPU計算はOMP・MKL各2スレッド、プロセスの最大RSSは2,199,528 KiB。WSL availableメモリの最小値10.91 GiB。GPU資源は[受入記録](docs/acceptance.md#修正版のgpu再確認)に記載した。
- コードと学習設定はGPU実行前後で一致した。固定venv、依存lock、承認済み入力は[修正時の記録](#cuda損失演算の修正と再確認準備)に記載した構成を使用した。前回GPUの証跡8件は保存先で再照合し、全件一致した。実行基盤側の承認操作原本、実効権限の完全な内訳と失効は取得できなかった。

今回の保存先は `/tmp/claude-practice-261202-l2-gpu-fixed-QotVEyzk/`。承認操作は `approval.txt`、実コマンドは `gpu-command.sh`、開始・終了と資源・試験の原ログは `gpu-run.log`、ツール応答は `tool-result.json`、予算計算は `summary.json` に記録した。原ログのSHA-256は `ac74a0490fd92a2b7e4d90581cef8433d1203db0426e3a6c6403ea6680832f34`、証跡一覧 `EVIDENCE-SHA256SUMS` のSHA-256は `0383f5b797cc37615f0aee6851184275686c8d7551a82355a0308b26c1dedf5d`。

100万有効tokenの見積もりは更新・評価・保存の計約90.5秒、起動などの見込みを含め約2分。GPU占有枠は変動を見込んで3分を推奨する。L2本学習は未開始。次は本学習用の起動コマンドを整備し、今回と同じ固定構成の個別学習枠を承認対象とする。停止上限は100万有効tokenまたは開始から2時間の早い方。[設定、容量、停止条件](docs/l2_recheck.md#修正版のgpu再確認と本学習の予算)

## L2本学習の起動準備

2026-12-03 JST。修正版のGPU再確認について利用者がG3.2〜G3.4の合格を確認した。全19件の証跡と一覧のSHA-256を再照合した。以前の不合格証跡とGPU再確認のcheckpointを保全した。本学習の起動準備を完了し、GPU単発承認を待つ。[受入記録](docs/acceptance.md#l2本学習の起動準備)

- [起動処理](src/minilm/pilot.py)と[GPU起動シェル](tools/l2_pilot_gpu.sh)を追加した。GPU再確認に合格した学習コアと設定の16件はハッシュ一致。採用設定はPython 3.12.3、PyTorch 2.15.0+cu132、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3。合格時の一覧のSHA-256は `15b2fdf5648cb993f8cd9f8069b3156a613d7685e10286a70fd37c8a6fd1e149`。起動用一覧は `d75c70b61a00c9ec45f139e0ab5e75083994b8a958597446e5630f6d641f514b`。[固定版と実行コマンド](docs/l2_recheck.md#本学習の単発起動)
- GPU側は専用FIFOだけを使い、checkpointとログは標準サンドボックスの保存係がファイルに書く。本学習の保存先は `/tmp/claude-practice-261202-l2-pilot-GF4YgbgI/`。予備実験の重み・optimizer状態は読み込まない。seed 261204から初期化し、承認済みtrainとvalidation、Tokenizerの固定SHA-256を照合した。test本文の読取り、データ再生成、本学習の更新は行っていない。
- `L2-PILOT-CPU` は69件合格、skip 0件、終了コード0、pytest計測5.52秒。プロセス経過6.63秒、CPU user 6.46秒、system 1.66秒、最大RSS 977,036 KiB。起動前確認時のWSL availableは13,737,116 KiB、Swapは4 KiB。空きはWSL 971,127,533,568バイト、Windows 1,512,061,366,272バイト。本作業でのGPU実行0回。
- `L2-PILOT-FIFO` はCPUの小規模fixtureで、4回保存して確定版が2世代だけ残ること、転送・SHA-256照合・CPU復元、許可外の要求の拒否を確認した。GPU形式の試験checkpointに入れたCUDA乱数は模擬値。`L2-PILOT-TIMEOUT` はCPUでTERM終了0.202秒とKILL終了0.301秒を確認した。試験ログは `/tmp/claude-practice-261202-l2-prep-0ctUGPVI/`。
- 作業時間は約8分、追加支出0円。次は3分の単発承認を得て本学習を1回実行する。正式受入はL0・L1の2件／全5工程（40%）。今回の実装とCPU検証は完了。本学習時の計測と独立レビューは未実施。

## L2本学習の実行と結果確認

2026-12-03 JST。利用者がRTX 5070 Ti 1台・1回、100万有効token、180秒以内、320 MiB、追加支出0円で承認したコマンドを実行した。開始 `18:15:11.791706140+09:00`、終了 `18:16:58.226538732+09:00`、経過106.435秒。更新処理は87.605秒、11,414.87有効token/秒、1,345更新で100万有効token。5周と第6周970系列。停止理由 `token_limit`、終了コード0。GPU起動は1回。[判定、損失曲線、checkpoint](docs/acceptance.md#l2本学習の実行結果)

- ベースHEADは `210735cb7d2d1b43b5c69feccf98688034e6a24a`。GPU再確認版のSHA-256一覧 `15b2fdf5648cb993f8cd9f8069b3156a613d7685e10286a70fd37c8a6fd1e149` と起動用一覧 `d75c70b61a00c9ec45f139e0ab5e75083994b8a958597446e5630f6d641f514b` が一致。Python 3.12.3、PyTorch 2.15.0+cu132、承認済みmanifest・train・validation・Tokenizerの固定値を起動ログに記録。コードと設定の変更なし。
- `L2-PILOT-RUN` は合格。固定入力、新規初期化、更新順と分母、予算、再利用回数、validationの評価間隔、保存回数・ハッシュ・CPU復元、容量、資源を原ログから照合し、12項目が一致した。validationの最終観測は1,300更新時でloss 0.292217、perplexity 1.339394。1,345更新時の追加評価は行っていない。test本文は未使用。
- 実行プロセスのCPU user 74.27秒、system 25.14秒、最大RSS 1,927,820 KiB。機器全体の最大VRAM 1,737 MiB、最高38℃、最大電力65.90 W、WSL availableメモリ最小11.13 GiB、Swap 4 KiB。GPU停止後に標準サンドボックスの保存係を停止した。保存係の終了コード143は停止操作によるもの。確定checkpointは2件、計118.47 MiB。保存時とディスクのハッシュが一致し、両方をCPUで復元した。
- 保存先は `/tmp/claude-practice-261202-l2-pilot-GF4YgbgI/`。承認内容は `approval.txt`、実コマンドは `authorized-command.txt`、ツール応答は `tool-result.json`、原ログは `training.log` と `writer.log`、復元の記録は `restore.log`。再集計手順 `summarize.py` と出力 `summary.json` を保存した。原ログのSHA-256は `1ec9de1b60bc4c0449db7c3939ac390b44687ab801d4eaa544e30ac27272139d`、証跡一覧は `ed3075e6bb38cfd43e4531ff93e60bf3234e669dd7f4678e2424f6b56366da73`。基盤側の承認操作原本、実効権限の全内訳と失効は未取得。
- 本学習と結果確認を完了。作業時間は約5分、追加支出0円。独立レビューには本学習の固定版、入力・サンプル順・有効token数の照合結果、validation曲線、2世代の原本と復元記録、既存のCPU・G3.2〜G3.4試験を引き継ぐ。正式受入はL0・L1の2件／全5工程（40%）。L2は技術合格で正式受入待ち。Gitのステージ、commit、push、PR操作は行っていない。

## L2独立レビュー指摘の修正

2026-12-03 JST。レビュー対象HEAD `08e20884d36148bb8d6775c9c165155d61482973` から、Medium 1件とLow 1件を修正した。GPU承認の原証跡に関するLow 1件は残存リスクとして記録した。L2の正式受入は保留。L0・L1が正式受入済みで、全5工程のうち2件（40%）。[受入記録](docs/acceptance.md#l2独立レビューへの対応)

- `L2-CKPT-ENOSPC`・`L2-CKPT-KILL`。checkpointを候補に書き込み、同期してSHA-256と形式を検証する。変更しないファイル2世代を指すマニフェストを原子的に切り替え、ディレクトリ同期後に旧世代を整理する。候補書込み中と確定直前のENOSPCを旧・新方式に注入した。7か所で実際に保存プロセスをSIGKILLし、確定前の旧2世代、確定後の最新と直前、再試行後の整理を確認した。容量確認と保存は同じ排他ロックで行う。
- `L2-FIFO-TIMEOUT`。FIFO接続前に時間制限を開始する。GPU起動を無効にしたCPUハーネスで読取り側を起動せず待ち、実設定の170.00秒で終了コード124を確認した。短縮したCPU試験でTERMの協調終了と、強制終了時に同じ実行グループの子プロセスが停止することを確認した。165秒で新規更新停止、170秒でTERM、180秒でKILLの設定を維持した。
- CPU回帰は既存69件と追加16件の計85件が合格。skip 0件、終了コード0。pytest 13.98秒、プロセス経過14.80秒、CPU user 11.65秒、system 2.41秒、最大RSS 998,524 KiB。別のCPU fixtureでは保存係がFIFO経由で4回保存し、最新と直前の2世代を保持した。依存はG1固定版のPython 3.12.3、PyTorch 2.15.0+cu132、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3。
- 本学習の `last.pt` と `previous.pt` は修正前後でSHA-256が一致し、容量・inode・更新時刻も一致した。修正版で読取り専用のCPU復元を行い、1,345更新・100万有効tokenと、1,300更新・966,497有効tokenを確認した。破壊試験の対象は専用一時領域のfixtureのみ。[ハッシュと容量](docs/acceptance.md#保存と資源)
- GPU再確認時の一覧は `15b2fdf5648cb993f8cd9f8069b3156a613d7685e10286a70fd37c8a6fd1e149`。現在の一覧は `9b5e19d6fc862ce71fc6721d7497d2d4eefd81316afb7676f4b0c1199d142d45`、起動用一覧は `36c3ba1331c307b9e8366d20b08f91a73c09227bd389c6c40095e16c98b4ffc4`。モデル・学習設定・入力は固定版のまま。試験と保全の証跡は `/tmp/claude-practice-261202-l2-review-jLtvrwqw/` に置いた。[版と復元手順](docs/l2_recheck.md#レビュー後の世代管理と待機時間)
- 作業時間は約9分、追加支出0円。GPUアクセス0回。本学習の再実行、test本文の読取り、L3・L4、commit・push・PR操作は行っていない。次は独立再レビューで、世代切替とFIFO待機の修正、CPU回帰と既存checkpointの保全、原証跡の未確認事項を確認する。

## L2の正式受入とL3の開始

2026-12-04 JST。利用者が独立再レビュー対象HEAD `c74796f450447f9a3b07887693a10be6bd83ee39` のL2を正式受入とした。Critical 0件、High 0件、Medium 0件、Low 1件。GPU承認原証跡の未取得は利用者受入済み。ほかの未検証事項は受入記録に残す。変更前のworktreeはクリーンで、L2の2世代は記録済みのSHA-256に一致した。正式受入はL0〜L2の3件／全5工程（60%）。[正式受入と残存リスク](docs/acceptance.md#l2の正式受入)

- `L3-CPU-REF`。同じTokenizer、文書別のBOS・EOS、系列長128の窓を使い、総NLLと有効予測数から平均NLL・perplexityを求める評価器を追加。CPU試験15件が合格、skip 0件。pytest 2.83秒、プロセス全体3.93秒、最大RSS 807,260 KiB。既存のL0〜L2回帰試験は再実行していない。
- `L3-VALIDATION`。2026-12-04 05:56:30〜05:56:40 JST、固定247文書・22,924有効予測を評価。平均NLLは初期重み7.519965、Unigram 3.302704、1,300更新版0.292217、1,345更新版0.289847。4候補の分母一致、CPU参照の最大差 `9.09e-13`、3件のTransformerの重み指紋の一致を確認した。CPU演算2スレッド、実経過10.46秒、CPU user 15.03秒、system 1.24秒、最大RSS 864,728 KiB。WSL available最小13,213,140 KiB、Swap 4 KiBで一定。評価プロセスは終了コード0。端末の回収応答は1で、理由は未確認。原ログ・計時記録と独立した再集計で結果を照合した。
- 選択基準は平均NLL最小、完全同値は早い更新版。評価前に設定のSHA-256 `4cc58ce5641f099c31354238f23f68ed9a6e1c3f556ddae67598d860a79d9a25` を記録した。採用は1,345更新版 `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c`。L2の2世代と証跡は再照合して一致した。依存はG1固定venv、Python 3.12.3、PyTorch 2.15.0+cu132、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3。
- 証跡の保存先は `/tmp/claude-practice-261202-l3-X3LhdhF7/`。原ログ `validation.jsonl` のSHA-256は `82acaff18e6efd99947abee120e66f23947f87a33c42d8c0f026b61fab1103d5`。証跡一覧は `e0d707ea8c1b448e2acafa72ec003f7f3cf1724e6ac107b1108d8796263adb7b`。最終条件 `frozen-test.json` は `c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab`。[固定版と承認事項](docs/l3_evaluation.md)
- 作業時間は約7分、追加支出0円、GPUアクセス0回。Test本文を開かず、評価条件の固定で停止した。最終Testの単発承認後に平均Test lossの必須条件を判定する。L4、追加学習、commit・push・PR操作は行っていない。[L3の受入記録](docs/acceptance.md#l3のvalidation評価と最終test準備)

## L3の最終Test評価

2026-12-04 JST、利用者が1,345更新版の採用と凍結済みの最終Testを承認した。開始HEADは `c74796f450447f9a3b07887693a10be6bd83ee39`。L0〜L2は正式受入済みで3件／全5工程（60%）。L3を含めた技術合格は4件／5工程（80%）。次はL3の独立レビューと正式受入。[必須条件ごとの判定](docs/acceptance.md#l3の最終test評価)

- `L3-FINAL-TEST` は合格。2026-12-04 06:07:14〜06:07:24 JST、固定255文書と23,574有効予測を3モデルで評価した。平均NLLは初期重み7.521057、Unigram 3.281401、採用版0.268187。採用版のPerplexityは1.307592。CPU参照のバッチ総NLLの最大絶対差は `9.09e-13`。既存のL3 CPU試験15件の結果を引き継いだ。凍結した評価コードと設定をそのまま使用した。
- 凍結ファイルのSHA-256は `c6f7eb16562f18810fd796a493f3d3d7a9ec25c20f31127eff2772fd62794aab`。PyTorch 2.15.0+cu132、Python 3.12.3のG1専用venvでCPU FP32の凍結コマンドを1回実行した。Test本文のSHA-256は実行中の読取り時に照合した。[入力、コード、設定、checkpointのSHA-256](docs/l3_evaluation.md)
- 実経過9.54秒、CPU user 11.23秒、system 1.50秒、最大RSS 899,556 KiB。CPU演算2スレッド、interop 1。WSL availableの最小観測値13,284,628 KiB、Swapは4 KiBで一定。実行時間60秒とRSS 2 GiBの上限内で終了し、コマンド、評価プロセス、端末応答の終了コードはいずれも0。GPUアクセス0回、追加支出0円。着手から原ログの独立集計までは約2分。
- 前回Validationは計時ログで終了コード0、原ログに4モデルの結果と選択記録を確認した。端末回収応答1の理由は未確認。今回の実行前後に評価プロセスの残存0件を確認した。採用版とL2直前版のcheckpointは実行前後でSHA-256・容量・inode・更新時刻が一致。初期重みと採用重みの指紋も評価前後で一致した。
- 証跡の保存先は `/tmp/claude-practice-261202-l3-X3LhdhF7/`。承認範囲は `final-test-approval.txt`、実コマンドは `final-test-command.sh`、計時と終了コードは `final-test.time` に記録した。実行前後のログでcheckpointの保全を確認した。Testの読取り前に `test-started.json` を排他的に作成した。原ログ `final-test.jsonl` のSHA-256は `c1438d27eb1800ec0bc0a3c235747f38209cfa4cff822ef3d5ec7b62aff6ad7f`。証跡一覧 `FINAL-TEST-SHA256SUMS` は `ab1c0bf5ad6d93c75309294bf80e50d54948a4557d6f89b6d548bfd262d48f8a`。集計スクリプト `verify-final-test.py` は保存済みログから指標と前後照合を確認し、本文を出力せずに `final-test-summary.json` を作る。
- 3件の固定生成例は本文とtoken IDをローカルだけに保存した。結果の解釈は同一合成文生成器の分布内に限る。近似重複と集合の代表性は残存リスク。モデル・データ・評価条件を固定して停止し、追加学習、Test再実行、L4、commit・push・PR操作は行っていない。

## L3の正式受入とL4のCPU試験

2026-12-04 JST、利用者が独立レビュー対象HEAD `a57c9a8926792140dff3d61672598ae3453ff760` のL3を正式受入とした。Critical 0件、High 0件、Medium 0件、Low 1件。Validationの端末回収応答1の理由は未確認で、利用者受入済み。開始時にローカルHEAD、追跡ブランチ、Draft PR #17の公開HEADが同じSHAであることを確認した。[正式受入記録](docs/acceptance.md#l3の正式受入)

- `L4-CPU-FIXTURE`。キャッシュなしのGreedy生成を先に作り、参照経路の試験17件を通した。採用モデルのforwardを維持し、各層にKey・Valueを保存するprefillと逐次decodeを追加した。右padding、行ごとの位置・停止、キャッシュの確保上限とresetを検証した。
- `L4-CPU-PARITY`。許容差 `atol=1e-5`、`rtol=1e-4` の設定を09:49:45 JSTに固定した。採用モデルの836位置で最大絶対差 `5.48363e-6`。固定3例のGreedy IDと停止理由がキャッシュの有無、単独・混在長batch、L3参照版で一致。固定3例は各32 token、EOSなし、UTF-8厳密復号正常。第2例は英単語trigramの再出現5回だった。採用重みの実行前後の指紋は `6e62a0e1fc388ad805009484e469c81245b954c22551f4fd220cc0709ff4ffa6` で一致した。
- `L4-CPU-BENCH`。09:53:44〜09:54:16 JST、CPU FP32、2演算スレッド・interop 1。ウォームアップ3回、計測10回。中央値の生成速度は入力32・batch 1で213.40から613.03 tokens/s（2.87倍）、入力128・batch 4で124.89から1,094.97 tokens/s（8.77倍）。KVの理論容量と実ストレージはそれぞれ786,432 B、7,864,320 Bで一致。全体の実経過32.26秒、CPU user 50.77秒、system 2.59秒、最大RSS 906,052 KiB、終了コード0。WSL availableメモリの最小観測値12,722,416 KiB、Swap 0 KiBで一定。GPU利用0回。[計測時間の内訳と資源](docs/l4_inference.md#cpu性能)
- `L4-CPU-REGRESSION`。09:54:52〜09:55:08 JST、既存100件と追加38件の計138件が合格。skip 0件、実経過15.27秒、pytest 13.80秒、CPU user 11.80秒、system 2.45秒、最大RSS 976,640 KiB、終了コード0。G1のPython 3.12.3、PyTorch 2.15.0+cu132、pytest 9.2.0、NumPy 2.5.5、Tokenizers 0.23.3を再利用した。試験後に生成モジュールの空行の空白を削除し、Pythonの構文木の一致を確認した。
- 採用checkpoint `4c14c309804dd2f7b2cf27ce622b069a4bf3347b951e183f22af5269c9154d5c`、L2の直前世代、Tokenizer、評価コード、固定設定、L0のmanifest・train・Validation、L3原ログと引継ぎ証跡のSHA-256が一致した。承認済みTest本文にはアクセスせず、試験のTest経路は専用fixtureだけを使用した。追加学習は行っていない。
- 測定設定のSHA-256は `1dba55e960d0514817da9bd97d8c63c60104dcb14d7f15d74286183c88f467c8`、実装と試験の一覧は `fbd2f81e539cf5874947a9da6e0c3b3be47fd5168970a732361545bf1dd82049`、測定集計は `8098c53c1335ab45a893f85de10cf0ae6d527404f2e58eed5c5f142d60c82834`。ローカル証跡は `261202/artifacts/l4-cpu-20261204/` に保存した。
- 技術合格5/5工程（100%）、正式受入4/5工程（80%）。作業時間は約11分、追加支出0円。L4は技術試験完了で停止した。次は統合担当が差分を固定し、独立レビューで全位置の比較、固定3例、測定条件と分母、既存成果物の保全を照合する。GPUの性能測定はL4の必須条件に含まれない。近いlogitsの順位差と固定例の代表性を残存リスクとして引き継ぐ。commit・push・PRの変更は行っていない。[L4の技術判定](docs/acceptance.md#l4の技術試験)

## 統合時の証跡保全

L0〜L4の保存済み証跡と承認済みの学習済み成果物は、Git管理外の `261202/artifacts/final-review-20261204/` に保全した。保全先の `ARCHIVE-SHA256SUMS` でコピーを照合した。最終Test本文は対象外とし、最終Testの原ログと固定生成例はローカルで保全した。

L4はCPU回帰のJUnit XMLと終了記録を照合した。性能測定の4条件・計40試行から中央値と生成速度比を再計算し、KV領域の実ストレージと理論容量を照合した。固定3例の生成IDと停止理由をL3原ログと照合した。READMEにG1固定環境の復旧、学習記録、CPU Validation、生成・計測への入口を追記した。試験、GPU実行、学習、最終Testの再実行は行っていない。[最終レビューへの引継ぎ](docs/acceptance.md#最終レビューへの引継ぎ)

測定時と確定版の `generate.py` のSHA-256は異なる。実装担当は試験後に空行の空白を削除し、構文木の一致を確認したと記録した。統合時は修正前のファイルを取得できず、構文木の一致は独立には確認していない。測定結果は取得時の証跡として引き継ぐ。

## 独立最終レビューへの対応

2026-12-04 10:55:05〜10:55:37 JST、独立最終レビュー対象のHEAD `d8c54c683b3cd8e746e3db604706b1c9dded3385` でL4のCPU測定を1回実行した。測定前後で確定版 `generate.py`、測定コードと設定、Tokenizer、L3凍結条件、checkpoint 2世代のSHA-256は一致した。全CPU回帰は前回の138件合格の証跡を参照した。生成結果の原文はローカル証跡に保管した。

各条件の中央値は32 × 1で225.44 → 736.18 tokens/s（3.27倍）、128 × 4で138.57 → 1,107.59 tokens/s（7.99倍）。実経過32.06秒、CPU user 47.78秒、system 3.27秒、最大RSS 903,176 KiB。WSL availableメモリの最小観測値12,503,180 KiB、Swap 0 KiB、追加支出0円。GNU timeの終了記録は0。端末回収応答は1で理由は未確認。stderrは空で、4条件の全40試行から中央値を再集計し、出力のハッシュとKV容量が前回の記録に一致することを確認した。[前回値と再測定値](docs/l4_inference.md#cpu性能)

既存の `261202/artifacts/final-review-20261204/ARCHIVE-SHA256SUMS`（SHA-256 `d4e478e3640612abe9d9009602e14305a3395bdf3e34e0c710b2e37b85a63719`）にある210ファイルと、`261202/artifacts/l4-cpu-20261204/EVIDENCE-SHA256SUMS` の対象を測定前後に照合した。すべて一致した。再測定の証跡は別のGit管理外ディレクトリ `261202/artifacts/l4-cpu-final-20261204/` に保存した。最終Test本文は今回の照合対象外。[証跡一覧とハッシュ](docs/l4_inference.md#独立レビューへの引継ぎ)

独立最終レビューのLow 3件に対応し、ルートREADMEの一覧、L4の配置・実行手順、確定版でのCPU再測定を引き継いだ。過去の受入済みLow 4件は[受入記録](docs/acceptance.md#利用者が受入済みのlow指摘)に記載した。
