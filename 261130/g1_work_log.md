# G1 共通開発環境の調査・導入候補

2026-12-01 JST。対象は `kenobix/Claude_practice` の `/home/kenshin/projects/Claude_practice`。開始時のGitHub `main`、ローカル `HEAD`、`origin/main` はいずれも `a24a30c2dde0bf9810fe24acf7d255d00873d156`。ローカルは `main` にあり、ステージ済み・未ステージ・未追跡の変更はなかった。別worktree `/tmp/Claude_practice-261130` の未ステージ差分は保全した。 [PR #15の統合コミット](https://github.com/kenobix/Claude_practice/commit/a24a30c2dde0bf9810fe24acf7d255d00873d156)

## 作業枠

G0は受入済みで、実働時間は正確に復元できず未確認。利用者はこのため、従来のG0＋G1合計6時間をG1単独の最大4時間に変更することを承認した。G3は作業最大4時間、GPU実行合計60分以内、同時1ジョブ。追加支出は0円。その他の予算、停止、再開および保証には承認済み計画の条件を適用する。同一原因の修正が2回失敗するか、2時間進展がなければ再試行を止める。 [全体計画](next_project_plan.md#暫定予算と停止条件)・[共通の環境計画](plan_development_environment.md#g1の手順)

| 計測範囲 | 開始・終了（JST） | 消費・残枠 |
|---|---|---|
| 今回の調査・選定・試験案作成 | 10:50:41 ～ 11:00:02 | 9分21秒・残り3時間50分39秒 |

## 既存環境

| 項目 | Codex実行環境での観測 | 通常WSLでの状態 |
|---|---|---|
| OS・資源 | Ubuntu 24.04.5 LTS、WSL2 `6.18.58.1-microsoft-standard-WSL2`、x86-64、glibc 2.39。Ryzen 7 7700、16論理CPU、メモリ15 GiB（available 13 GiB）、swap 4 GiB（使用0）、WSL空き925 GiB、Windows C: 約1.4 TiB空き | G0で同じOS・CPU・WSL割当を確認済み。物理RAM 32 GB。G0時点ではWSL空き926 GiB、Windows C: 約1.4 TiB空き |
| Git・GitHub | Git 2.43.0、gh 2.45.0。本セッションでは `gh auth status -h github.com` が終了0。ローカルGitでGitHubへのHTTPS接続は確認できず、リモートSHAはGitHub連携で確認した | G0でgh認証とHTTPSを確認済み。G1受入でこの端末からGit・ghの読み取り操作を再確認する |
| エディタ・エージェント | VS Code Remote CLI 1.146.0、Codex CLI 0.167.0、Remote Serverに登録された `openai.chatgpt` 26.1120.50957。拡張の画面操作は未確認 | G0でRemote WSL接続とCodex拡張の起動を利用者が確認済み。通常WSLで起動中の拡張の正確な版は未確認 |
| 設定・スキル | ルート `AGENTS.md`、`.agents/skills` の `frontend-design` と `yomiyasu`、同じ実体を参照する `.claude/skills` のリンクを確認。`skills-lock.json` はfrontend-designを記録。プロジェクト共通、個別、Codex同梱のスキルがある。`.claude/settings.json` の `sudo apt` 許可は試験環境に持ち込まない | 通常WSLの別クライアントや利用者単位の追加スキルは未確認。remotion-best-practicesは `260402/` 個別配置 |
| Java・TLC・SANY・Go | `java`、`javac`、`go` はPATHから解決できず、調査した標準位置に実行物を確認できなかった。TLC・SANY用JARは調査範囲に見当たらない | PATH外、別checkout、既存配布物を含む導入状態は未確認 |
| Python・pip・venv | Python 3.12.3（Ubuntu `3.12.3-1ubuntu0.17`）、pip 24.0（`24.0+dfsg-1ubuntu1.3`）、`python3.12-venv` `3.12.3-1ubuntu0.17`。`venv` のCLIと `ensurepip` 24.0を確認。現在のインタープリタに `torch`、`pytest`、`numpy`、`tokenizers` の配布メタデータとimport先はなかった | OS提供のPythonとpip・venvを再利用する候補。別venvを含む既存のパッケージと、通常WSLの正確なパッケージ版は未確認 |
| CUDA | `/usr/lib/wsl/lib/libcuda.so.1` が存在。`nvidia-smi` はNVMLアクセスをOSに拒否された。調査したPATH・標準位置で `nvcc` は確認できず、GPU演算は未実施 | G0の実測でRTX 5070 Ti、16,303 MiB、NVIDIA-SMI 615.78.05、KMD 617.42、CUDA UMD 13.4。CUDA Toolkitや既存venvからのGPU演算は未確認 |

Codexで観測できないツールは、通常WSLで既存の候補を確認してから導入要否を確定する。既存版が同じ要件と来歴を満たせば再利用する。始めに `type -a java javac go python3`、JavaとGoの版、既存JARのパス・SHA-256、利用予定インタープリタの `python -m pip --version` と `python -m pip show torch pytest numpy tokenizers` を採取する。JARの探索は既存ツール置き場に限定し、認証情報は記録しない。 [G0の観測記録](plan_development_environment.md#g0で確認した実機環境)

## 必須の導入候補

以下は対象の既存版を再利用できない場合の候補。現在版の判明状況は上表を参照。ハッシュは公開メタデータ上の期待SHA-256であり、配布物の実バイトは未取得。候補はすべて現在のWSL一般ユーザーによる専用ディレクトリへの書き込みで導入する想定。提供元へのHTTPSによる取得は導入工程に限り、fixture実行はオフラインとする。

| ツール・候補版 | 配布物・提供元・ソース対応 | 期待SHA-256 | 互換性・ライセンス・理由 |
|---|---|---|---|
| Java Eclipse Temurin JDK **21.0.13.1+2** | `OpenJDK21U-jdk_x64_linux_hotspot_21.0.13.1_2.tar.gz`。Adoptiumの公式Linux x64リリース。対応するAdoptium OpenJDKタグのソース `7a7090bd432d6e8b4e6106593957513a84e7add4`。配布元のリリースメタデータとJDKに同梱する版の情報で対応を照合する | `bb8a93f9ae6e7a693b2b721e85dbeff26ae1a77447985a8d7afcdd9c7cf6222e` | OpenJDKはGPL-2.0 with Classpath Exceptionが基本。配布物の `legal/` と依存するOSの共有ライブラリを確認する。TLC・SANYのJava 11以上を満たすLTS版。 [公式リリース](https://github.com/adoptium/temurin21-binaries/releases/tag/jdk-21.0.13.1%2B2)・[JDKソース](https://github.com/adoptium/jdk21u/commit/7a7090bd432d6e8b4e6106593957513a84e7add4) |
| TLC・SANY **1.8.0**（固定ビルド） | TLA+公式リリースの `tla2tools.jar`。`v1.8.0` と `rolling` が調査時点で指すソースは `40a7882d69f4d99c29b431d53345417a17812625`。両リリースのJARの公開ダイジェストが一致。取得前後にリリースの参照とビルドを照合する | `df7cef5d37bcca879817424c001696e07fd094d68a72690449af3045fd972469` | MITと同梱物の告知を確認。Java 11以上。SANY（構文・意味の検査）とTLC（有限状態の検査）は同一JARを使う。公式のプレリリース配布先では同名ファイルが差し替わるため、版名に加えコミットとハッシュを固定し、不一致なら使用を止める。 [公式リリース](https://github.com/tlaplus/tlaplus/releases/tag/v1.8.0)・[対象ビルド](https://github.com/tlaplus/tlaplus/actions/runs/46088110936)・[使用要件](https://github.com/tlaplus/tlaplus#use) |
| Go **1.27.4** | `go1.27.4.linux-amd64.tar.gz`。go.dev公式配布、タグ `go1.27.4` は `7b2881024c95a11ddb86663a616340aa3a88b67f` | `7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840` | BSD-3-Clause。固定DB `e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa` の `go.mod` が `go 1.27.4` を要求。外部moduleのrequire宣言と `go.sum` は固定版ツリーに見当たらない。WSLのLinux amd64版を使用。 [公式配布](https://go.dev/dl/#go1.27.4)・[ソース](https://github.com/golang/go/tree/go1.27.4)・[DBのgo.mod](https://github.com/kenobix/Claude_practice/blob/e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa/261118/kv-engine/go.mod) |
| PyTorch **2.15.0**（PyPI既定のCUDA 13.2） | `torch-2.15.0-cp312-cp312-manylinux_2_28_x86_64.whl`、PyTorch公式PyPI配布。ソースタグ `v2.15.0` のコミット `31a77fc9c0a7c6fff15a1ff58c743f53b1a9d457`。取得後、導入前にwheel内の `torch/version.py` の `git_version` と `cuda` を読み取り照合する | `6d8c86f4e33a9f12a58149bd9b0d64351632b8eb44479be8ff85e5389932dd79` | Python 3.11以上。配布物はBSD-3-Clauseほか同梱コードの複合ライセンス。G1のCPU演算とG3のCUDA検証に同じwheelを使用。別インデックスの `+cu132` wheelはこの承認候補に含めない。 [PyPI配布](https://pypi.org/project/torch/2.15.0/)・[公式リリース解説](https://pytorch.org/blog/pytorch-2-15-release-blog/)・[固定ソース](https://github.com/pytorch/pytorch/tree/31a77fc9c0a7c6fff15a1ff58c743f53b1a9d457) |
| pytest **9.2.0** | `pytest-9.2.0-py3-none-any.whl`、pytest公式PyPI配布。ソースと公開の証明 `ae1d0ff57b8bd4252da9ade7353523ac0ac73281` | `07acdcf88ec174f907dc01af70bf52d49b014bbab03faeeade31c96b18c2e588` | MIT、Python 3.10以上。`iniconfig`、`packaging`、`pluggy`、`pygments` を含む依存を固定。G1 fixtureと後続のテスト実行に使用。 [配布・来歴](https://pypi.org/project/pytest/9.2.0/)・[依存宣言](https://github.com/pytest-dev/pytest/blob/ae1d0ff57b8bd4252da9ade7353523ac0ac73281/pyproject.toml) |
| NumPy **2.5.5** | `numpy-2.5.5-cp312-cp312-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl`、NumPy公式PyPI配布。ソースタグ `afcbc6d21a88a7b59c5bfe115198e24ed51b3dae`、公開ワークフローのコミット `ef53c697b0dc7898c38b077844ed30ee69dedf5c` | `704d819265e5d1064d932968e9ee85fff2103ccc78c05b878c06943ba27b8507` | Python 3.12以上、観測したglibc 2.39はwheelの要件を満たす。BSD-3-Clauseと同梱物の0BSD、MIT、Zlib、CC0-1.0。G1の固定配列とTorch/NumPy変換に使用。 [配布・来歴](https://pypi.org/project/numpy/2.5.5/)・[ソース](https://github.com/numpy/numpy/tree/afcbc6d21a88a7b59c5bfe115198e24ed51b3dae) |
| Hugging Face Tokenizers **0.23.3** | `tokenizers-0.23.3-cp310-abi3-manylinux_2_17_x86_64.manylinux2014_x86_64.whl`。Hugging Face公式PyPI配布。ソースと公開の証明 `301277072263fb3830eb66eec7e47adadf76f1dc` | `376851d22bcf9d650a5c3090bb83e6cf9e895fbf0595369fa4cd43c1f69b5f87` | Apache-2.0。CPython 3.10以降の安定ABIとglibc 2.17以上。`huggingface_hub>=0.16.4,<3.0` 以下を固定。G1の自作文字列fixtureとL0の比較用。Hub認証や実データ取得は不要。 [配布・来歴](https://pypi.org/project/tokenizers/0.23.3/)・[依存宣言](https://github.com/huggingface/tokenizers/blob/301277072263fb3830eb66eec7e47adadf76f1dc/bindings/python/pyproject.toml) |

### CUDAの互換性と依存の確定手順

NVIDIAの表でRTX 5070 TiはBlackwell、Compute Capability 12.0。PyTorch 2.15の公式サポート表でBlackwell 12.0とPython 3.12が対象。既定wheelのCUDAは13.2系で、公式リリース解説は13.2.2でのビルドを示す。G0実測のWindows側617.42はCUDA 13.2系に対応するR595系列より新しく、WSLにはWindows側ドライバが `libcuda.so` として公開される。ここまでの互換性は資料による判定。実際のwheelのCUDA版や依存は取得後のメタデータで照合し、GPU演算・数値比較・速度・停止と再開はG3で判定する。Windows側ドライバを維持し、システムCUDA Toolkit・`nvcc`・WSL側GPUドライバの追加は候補に含めない。 [NVIDIA GPU一覧](https://developer.nvidia.com/cuda/gpus)・[NVIDIA 617.42](https://www.nvidia.com/en-us/geforce/drivers/details/280102/)・[CUDA 13.2.2の要件](https://docs.nvidia.com/cuda/archive/13.2.2/cuda-toolkit-release-notes/index.html)・[CUDA on WSL](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)・[PyTorch固定サポート表](https://github.com/pytorch/pytorch/blob/31a77fc9c0a7c6fff15a1ff58c743f53b1a9d457/RELEASE.md)

| 依存の候補と公表値 | Linux x86-64向け期待SHA-256 | 確認状況 |
|---|---|---|
| NVIDIA公式 `cuda-toolkit==13.2.2` のメタパッケージ。公開表の `nvidia-cuda-runtime`・`nvidia-cuda-nvrtc` は各 `13.2.86`、`nvidia-cublas` は `13.4.1.3` | `cuda_toolkit-13.2.2-py2.py3-none-any.whl` は `d12edc1aad1356236a2ee10c0d794b1aff5d3e79bfeca54867c3bb8e5afd87b0` | 同メタパッケージはライブラリの選択用。構成を決めるのは対象wheelの `Requires-Dist` と選択されたextras。 [公式配布・構成表](https://pypi.org/project/cuda-toolkit/13.2.2/) |
| NVIDIA公式 `nvidia-cudnn-cu13==9.26.0.51` | `9c976d539786698c71d6bcdbe2053b7485fae062ff7e1215d2f2ff67b1a2149a` | PyTorchサポート表とPyPIを照合。NVIDIAの配布ライセンスを確認する。 [公式配布](https://pypi.org/project/nvidia-cudnn-cu13/9.26.0.51/) |
| NVIDIA公式 `nvidia-nccl-cu13==2.30.7` | `cefa7fdb9710efd0f39c5f1be1d61ff6fc9a996c451265bd7fbdcf9455ed4b50` | PyTorchサポート表とPyPIを照合。実際に入るwheelとソース対応は解決後に照合する。 [公式配布](https://pypi.org/project/nvidia-nccl-cu13/2.30.7/) |

Codexのシェルから公式配布先へのDNS解決ができず、対象wheelの依存解決は未実施。通常WSLで既存pipの `--dry-run --ignore-installed --only-binary=:all: --report` を使い、公開PyPIから候補版について解決結果を採取する。報告のURL・パッケージ名・正確な版・SHA-256・環境マーカーを確認し、wheelの `METADATA`、ライセンス、出所と照合する。NVIDIAの非公開部分はソースSHAを未確認とし、ベンダー公式リリースと配布物の対応、および許諾条件を記録する。G1の供給網審査に必要な根拠を確認できない依存は導入を保留する。追加CLI、版変更、または新たな権限が必要になれば、正確な内容を示して利用者承認を得る。承認後は全推移依存の `==` とSHA-256を含む対象環境のlock、および検証済みのwheelhouseを用い、`--no-index --require-hashes --only-binary=:all:` で再現する。 [pipの報告形式](https://pip.pypa.io/en/stable/reference/installation-report/)・[ハッシュ照合](https://pip.pypa.io/en/stable/topics/secure-installs/)

## 配置・検証・復旧

| 対象 | 配置・固定 | 検証と復旧 |
|---|---|---|
| 形式検証 | WSL側 `~/.local/share/claude-practice/g1/261201/` 以下の版別ディレクトリにJDK、JAR、Goを置く。`JAVA_HOME`、`TLA_JAR`、Goのキャッシュや `GOTOOLCHAIN=local` は対象コマンドの環境だけで指定し、Goの実行時の自動取得を止める。DB用は固定SHAの別checkoutで作業する | `java -version`、JAR実測hash・内蔵ビルドID、SANYとTLCの起動、`go version`、固定module要件、正常・異常fixtureを記録。撤去は対象の版の参照を外し、専用配置分だけを撤去。DBや既存worktreeの変更は保全 |
| MiniLM | WSL側 `~/.local/share/claude-practice/g1/261202/` 以下に既存Pythonによる専用venvとwheelhouseを置く。`--system-site-packages` は使わない。絶対パスでvenvのPythonを呼び、プロジェクト別に一時ファイルとcacheを置く | `sys.executable`・`sys.prefix`、版、`pip check`、CPU fixture、Torchのビルド情報を確認。撤去は専用venvの参照を外し、対象venv・専用キャッシュのみを撤去。復旧は承認済みlockと検証済みwheelから新しいvenvに再現 |

いずれもsudo、管理者権限、WindowsやWSLの設定、グローバルPATH、ログインシェル設定への変更を必要としない構成を選ぶ。通常WSLで公開配布先へのHTTPSと書き込み先を確認し、現在の境界内で実行できない場合は保留する。Windows・WSLともに50 GiBの空き容量下限を維持する。合計30 GiBは環境・データ・重みの見積もり。実行前に空き容量とダウンロード・展開後の占有を再確認する。

## スキルとエージェント

| 候補 | 今回の判断・代替・導入時のリスク |
|---|---|
| Superpowers `systematic-debugging` | 見送り。固定入力、失敗ログ、原因仮説、1変数での再試行を既存手順で記録できる。追加時は上位フローとの重複、広いshell操作・ログ採取範囲を確認する |
| Superpowers `verification-before-completion` | 見送り。既存の必須試験IDと生ログの照合、別コンテキストの独立レビューで代替できる。追加時は全体再実行の指示や既存受入手順との競合を確認する |
| TLA+ AgentSkills | G1では見送り。V0で実装の状態・遷移対応表に具体的な不足が出た時点で検討。固定ソースを読み、利用するSANY・TLCの公式資料で代替できる。追加時は対象外コードの読み取りや生成仕様の誤対応を確認する |
| nanoGPT関連 | G1では見送り。L1で小構成の実装に具体的な不足があれば検討。論文・原典と固定CPU fixtureで代替できる。追加時は取得・学習コマンドや版・データ・計算予算を分けて審査する |
| Hugging Face関連 | G1では見送り。L0のデータ処理やTokenizer比較に具体的な不足があれば検討。公式API資料とローカルfixtureで代替できる。追加時はHubアクセス、資格情報継承、データ・ログ送信を確認する |

既存の同梱スキルと指定済みの共通手順を使い、プラグイン同梱分を複製しない。Docker、Node.js、Claude Code、OpenCode、ローカルLLM、VS CodeのTLA+拡張、torchvision、torchaudioの新規導入案は今回の必須構成に含めない。 [承認済みの候補表](plan_development_environment.md#候補別の導入方法)

## G1の受入試験案

全項目が未実施。固定入力と期待値を実行前に記録し、クリーンcheckoutで試験ID、対象SHA、実行コマンド、版、権限・通信範囲、終了コード、標準出力・エラーと副作用の有無を保存する。

| 試験ID | 手順と合格条件 |
|---|---|
| G1-VERSION | `git rev-parse`、許可されたGitHub読み取り、Remote WSLでのcheckout利用を確認。JDK・JAR・Go・Python・pip・依存の版と取得hashを記録した一覧に照合。クリーンcheckoutで絶対パスと環境を再設定し、同じ証拠を取得する |
| G1-SEPARATION | Go・Javaのプロセス環境とPythonの実行パス・import先・cacheを照合し、一方の依存やユーザーsite-packagesが他方へ入らないことを確認。固定DBのcheckoutと二つの開発worktreeの書き込み先を区別する |
| G1-CPU-V | 初期値 `x=0`、遷移 `x'=1-x`、不変条件 `x ∈ {0,1}` の小さなTLA+ fixtureを使う。SANYは正常・異常両版の構文・意味解析に成功する。TLCは正常版で全探索を完了し、異常版の遷移 `x'=2` で指定の不変条件の違反と反例を返す。Goは `strconv.Atoi` で `"42"` を42と照合し、負例 `"x"` を同じ成功経路に渡して対象テスト固有の診断で失敗させる。`go test -json -count=1` の対象IDについて `run` と `pass` または `fail` を各1件、固有診断と終了コードを照合する。TLCはJVM 4 GiB、2 workers、1実行10分以内 |
| G1-CPU-L | GPUのデバイスを渡さず、CPUでNumPyの `int64` 配列 `[1,2,3]` をTorchへ変換し、`int64` と和6を確認。固定語彙 `{"[UNK]":0,"hello":1,"world":2}` と空白区切り前処理で `hello world` のID `[1,2]` と復号を照合する。異常例は同じ文字列に対し検証用期待値を `[2,1]` にしたfixtureを実行し、対象pytestがID不一致の固有診断で失敗することを確認。pytestでID別に件数・成否・終了コードを照合。TorchのCUDAビルド情報は記録だけ行う |
| G1-ALLOW | 同じ実行権限で、公開可能な入力fixtureの読取り、専用の出力先への書込み、許可された実行コマンドが成功することを確認。通信を必要とする取得経路は対象ホストと許可範囲を事前に確定し、その範囲でのみアーティファクトが取得できることを別に確認 |
| G1-DENY | 秘密情報を含まないcanaryを使い、許可マウント外の読取り・書込み、許可外の外部通信が実行環境で拒否されることを確認。拒否時はOSまたは承認層の結果と、ファイルが未変更・送信先に到達記録なしを照合する。単なるDNS障害や相手先不在は拒否の証拠に数えない。実行プロファイルにshell以外の外部接続手段がある場合も、同じ許可範囲を照合する |
| G1-APPROVAL | 害のない試験ファイルの指定先への操作など、実際に承認が必要な最小の操作を使う。未承認は拒否され副作用がゼロ。明示承認済みの操作と引数・出力先だけが成功。対象外なら適用外の理由を記録する。恒久的な権限付与を試験の手段に使わない |
| G1-REPRO | 共有環境に変更があれば専用PRと独立レビュー・利用者承認・統合を経て、統合後の完全SHAで最小fixtureと影響する拒否試験を再実行。共有設定に差分がなければ専用PRを省き、固定基準SHAで実行。端末固有の変更は版・対象端末・許可・差分・撤去手順を記録し、独立確認と利用者承認を得てクリーンcheckoutで再現 |

Git worktreeはファイルの変更範囲を分ける。読取り・書込み・通信は実行環境の権限、マウント、ネットワーク制限で強制する。今回のCodex環境では通常WSLの承認経路や隔離プロファイルの実効性は未確認。既存の実行プロファイルで必須の隔離を確認できなければG1受入を止める。最優先リスクがOPENなら該当する本実行を止め、限定試験は承認済みの範囲だけで実施する。AI利用残枠は未確認。 [G1受入条件](plan_development_environment.md#g1の受入)・[リスク台帳](risk_register.md)

## 承認待ち

再利用できる版の有無を通常WSLで確認したうえで、上記7候補の正確な版・取得元・ユーザー領域への配置を一括承認の対象とする。PyTorchの推移依存の固定と、配布物のハッシュ・来歴の照合は導入前に完了する。新規導入・版変更に追加されるCLIは、その版・用途・必要権限を再提示して承認を得る。調査時点では候補の取得・導入は未実施。G1の受入結果は未判定。

## 一括承認後の導入・限定試験

2026-12-01 JST。利用者は、既存環境を再利用できない場合に限り、表の7候補と導入に必要な通常の依存を承認した。追加CLIや承認対象の版変更は個別承認を要する。G1の上限は4時間、引継ぎ時点の消費は9分21秒、残りは3時間50分39秒。追加支出は0円。

GitHub `main`、ローカル `HEAD`、`origin/main` はすべて基準 `a24a30c2dde0bf9810fe24acf7d255d00873d156` と一致した。基準のツリーは `de5f0be121f286d0881456134dca3a7a5b2f9881`。本作業のリポジトリ内差分は、この未追跡の作業記録への追記のみ。別worktree `/tmp/Claude_practice-261130` は10件の未ステージ差分を保持し、開始・終了時の `git diff --binary` のSHA-256はともに `b4a1f13ba3004cb18cf91c06742a71476bd4955d6c68599ea0a5b84f7cc1a44c`。ステージ差分と未追跡ファイルはなかった。作業領域を分けるために `/tmp` に基準SHAの独立したクリーンcheckoutを作った。

### 既存版・配布物・配置

CodexからはUbuntu WSL2のPython 3.12.3、pip 24.0、venvを確認した。WSL側空き925 GiB、Windows側空き約1.4 TiB、WSLのavailableメモリ13 GiB、swap使用0。通常WSLのログイン環境での実測は未取得。CodexのシェルからGitHub、go.dev、PyPIへのHTTPSは名前解決で止まり、`curl` は終了コード6。導入先の親 `~/.local/share` での模擬ファイル作成は `EROFS` で拒否された。予定の専用パスに新規導入したものは0件。

| 対象 | 既存物と今回の扱い | 通常WSLで再開する際の配置 |
|---|---|---|
| Temurin JDK 21.0.13.1+2、TLC・SANY 1.8.0、Go 1.27.4 | 観測できたPATH・パッケージ・標準配置に実行物を確認できなかった。JDKとTLCは公式リリースの公開hashとソースタグを、Goは固定タグと上記配布情報を照合した。実ファイルの取得・照合と通常WSLの再利用可否は保留 | `~/.local/share/claude-practice/g1/261201/` のツール別・版別配置。Goは `GOTOOLCHAIN=local` |
| Python 3.12.3・pip 24.0・venv | OS提供の既存版を一時venvの作成に再利用した | MiniLM専用venvの作成時も、要件を満たす既存Python・venvを再利用する |
| pytest 9.2.0 | 別用途venvの既存版を検証した。PyPIの公開値とキャッシュ内のwheelを照合し、既存venvの対象ファイルもwheelと一致した。検証済みファイルの写しだけを使って単体の限定試験を実施した | MiniLM用の全依存lockと一致する場合に既存のwheelを再利用する。既存venvは変更しない |
| PyTorch 2.15.0 CUDA 13.2、NumPy 2.5.5、Tokenizers 0.23.3 | 観測した別用途venvにはPyTorch `2.14.1+cu130` とNumPy `2.5.4` があった。今回の構成での互換性、来歴、専用環境への再利用は未確認。対象4配布物全体のlock、実バイト、推移依存とPyTorchの内蔵ビルド情報は未確認 | `~/.local/share/claude-practice/g1/261202/venv` に、審査したwheelhouseから全依存の版とhashを固定して導入する |

pytest 9.2.0の限定試験に用いた依存は iniconfig 2.3.1、packaging 26.3、pluggy 1.7.0、Pygments 2.21.0。5配布物の公式SHA-256、実測SHA-256、照合ファイル数は `evidence/pytest-provenance.log` に記録した。MiniLMの推移依存全体の固定は通常WSLで解決結果を採取し、公開情報と実wheelを審査してから行う。NVIDIAの非公開部分のソースSHAは確認できる範囲を記録する。追加CLIが必要と判明したら別途承認を得る。追加スキルは見送り、既存の yomiyasu を作業記録の確認に使った。

### 受入試験と制約

| 試験ID | 期待値と実測 | 判定の適用範囲 |
|---|---|---|
| G1-VERSION・G1-SEPARATION | 3参照が基準SHAと一致。一時venvはPython 3.12.3、pip 24.0。システムsite-packagesの継承を無効にし、基本環境の `pip check` は終了0。 `evidence/codex-venv.log` | Codexでの基準と基本venvを確認。通常WSLの利用条件、両企画の実配置・依存分離、全依存の整合性は未検証 |
| G1-CPU-L / pytest単体 | 正常例は1件成功、終了0。異常例は `G1_PYTEST_EXPECTATION` の1件失敗、終了1。同じ結果をクリーンcheckoutから再現した。 `evidence/pytest-clean-replay.log` | pytest単体の限定試験を確認。専用venvでのPyTorch forward・backward、NumPy、Tokenizersは未実施 |
| G1-CPU-V | Java、SANY、TLC、Goの正常・異常のfixtureを用意した。対象ツールの実行は未実施 | 試験実行に必要な環境と配布物の照合待ち |
| G1-ALLOW・G1-DENY | Codexの許可領域で模擬ファイルの読取り・書込み・削除は成功。許可外の新規書込みは `errno=30`、副作用なし。AF_INETソケット生成は `errno=1`、外部へ送信していない。 `evidence/codex-boundary.log` | Codexの現在のshellだけを部分確認。権限外の読取り、許可先通信と拒否先を対照する試験、通常WSLの実行プロファイルは未検証 |
| G1-APPROVAL | 未承認拒否と承認済み操作成功を同じ実行プロファイルで比較する試験は未実施 | 7候補への版の承認は記録済み。操作の承認経路の試験は保留 |
| G1-REPRO・G1-ROLLBACK | 固定SHAでクリーンcheckoutを用意。基本venvを一時退避して元の実行パスが消え、同じ入力から再作成できた。終了0。 `evidence/codex-clean-recreate.log` | Codexの一時venvだけ確認。最終ツール構成の再現と端末固有変更の撤去・復旧は未検証 |

試験ログは `/tmp/claude-practice-g1-FKAgwh/evidence/` に保存した。試験ID、基準SHA、コマンド、期待値、観測値、終了コードの照合には上表とログを使う。通常WSLでの取得・監査・配置・検証は同じ一時領域の `normal-wsl.md` を参照する。fixture実行スクリプト全体の実機試験は未実施。GPU演算、数値比較、性能、停止・再開はG3の判定項目。

引継ぎ一式は `/tmp/claude-practice-g1-FKAgwh/g1-handoff.tar.gz` に保存した。配布物や認証情報は含めず、手順、fixture、実行スクリプト、限定試験のログ、各ファイルのSHA-256を収めた。アーカイブのSHA-256は `ca15de070a200e2ff3eb657303ab59e30a9e90d108b457cc7a9b972d6e76d02f`。

R02、R03、R05、R06は最優先のOPEN。該当する本実行を保留し、今回の承認範囲で模擬データを使った限定試験だけを実施した。実際の端末で配布物と固定依存、必須CPU試験、読取り・書込み・通信・承認境界、再現と復旧を検証し、別担当が証跡と対象SHAを確認する必要がある。利用者の受入承認を得るまでG1は保留。共有設定の変更はないため、環境設定用PRは作成していない。G1の受入後にG2の正式保留を記録し、その後にG3を開始できる。 [受入条件](plan_development_environment.md#g1の受入)・[リスク台帳](risk_register.md)

| 計測範囲 | 開始・終了（JST） | 消費 |
|---|---|---|
| 承認前の調査 | 10:50:41 ～ 11:00:02 | 9分21秒 |
| 承認後の調査・限定試験・引継ぎ資料作成 | 11:30:09 ～ 11:41:28 | 11分19秒 |

上記の計測時点でG1の累計は20分40秒、残り作業枠は3時間39分20秒。追加支出は0円。

## G1再開・導入と受入試験

2026-12-01 JST。基準は `a24a30c2dde0bf9810fe24acf7d255d00873d156`、ツリーは `de5f0be121f286d0881456134dca3a7a5b2f9881`。引継ぎアーカイブとマニフェストの22ファイルを照合し、GitHub `main`、ローカル `HEAD`、`origin/main` が基準に一致することを確認した。別worktreeの未ステージ差分10件を保全した。試験用checkoutは、ローカルリポジトリから完全SHAを指定して一時領域へ取得した。

初回の再開は12:03:22に開始した。JDKの転送が240秒の上限に達し、171,639,543 / 207,869,899バイトで停止した。実行で作った取得先の時刻から終了上限を12:09:07と見積もり、この区間の5分45秒を作業枠に計上する。利用者の再開指示を受けた13:18:41以降は、部分ファイルから同じURLのダウンロードを再開し、完全なファイルのSHA-256を照合した。セッションの中断から再開指示までの待機は計上しない。

対象操作ごとの承認を得て、通常のWSLホストで既存ツールを調査し、公式配布先へ接続した。調査範囲に再利用できるJava・TLC・Goは見当たらなかった。Python 3.12.3とpip 24.0を維持し、既存のキャッシュからpytest 9.2.0と、同じ固定候補に入ったiniconfig・pluggy・Pygmentsの4 wheelをSHA-256照合後に再利用した。

### System Verification Lab

Temurin JDK 21.0.13.1+2、TLA+ Toolsの配布タグ `v1.8.0` のTLC・SANY、Go 1.27.4を、それぞれ `~/.local/share/claude-practice/g1/261201/` の版別ディレクトリに配置した。3配布物の実測SHA-256が承認時の値と一致し、アーカイブに外部を参照するリンクや想定外のパスがないことを確認した。JDKのビルド対象は `8799347eca78943c35c07c3b1842df37f0467f11`。元の版タグ先 `7a7090bd432d6e8b4e6106593957513a84e7add4` はこのマージの第2親で、ビルド手順のソースは `8d9fd6fa96e5066571a13823b07c2934e5958d8b`。TLCのJAR内表示は `Implementation-Version: 2.0 2026-11-28`、ビルド元は承認時の `40a7882d69f4d99c29b431d53345417a17812625` と一致した。 [JDKのビルド対象](https://github.com/adoptium/jdk21u/commit/8799347eca78943c35c07c3b1842df37f0467f11)・[ビルド手順のソース](https://github.com/adoptium/temurin-build/commit/8d9fd6fa96e5066571a13823b07c2934e5958d8b)

Javaの最小実行とSANYの意味解析は終了0。TLCは正常例で全探索が完了して終了0、違反例は `TypeOK` と `x=0 → 2` の反例を返して終了12。Goは対象試験の正常例が終了0、異常例が固有診断を返して終了1。固定配布物から作り直した環境でもすべて再現し、一時コピーの退避と復旧を確認した。独立担当の指摘に沿って、runnerにTLCのTrace Explorer自動生成抑止、JVMの一時領域指定、直接指定した試験IDと実行件数の照合、fixtureの実行前後のハッシュ照合を追加した。TLCの標準モジュールの一時展開が専用領域内に収まることも再試験した。

### 隔離と単発承認

Codex既定プロファイルで許可領域の模擬読取り・書込みは成功し、許可外の新規書込みは `EROFS` で拒否された。AF_INETソケット作成は `EPERM` で拒否された。操作単位の承認を得たHTTPS照会は成功した。単発承認の前後で同一の模擬書込みを試し、事前の拒否と承認後の作成・削除を記録した。

許可範囲外の模擬ファイルはCodex既定プロファイルから読み取れたため、G1-DENY-READは不合格。模擬ファイルは承認を得て後片付けした。通常WSLの別プロファイル、すべての許可外通信先、承認対象外の引数・出力先への拒否は未確認。独立担当も同じ判定を確認した。この時点でG1の受入は保留。

証跡は `/tmp/claude-practice-g1-resume-MHmGZY/evidence/` に保存した。CPUと復旧の詳細は `native-tmpdir-retest.log` の各試験出力先、配布物は `native-artifact-audit.log`、隔離は `current-boundary.log`、単発承認は `before-command-approval.log` と `after-command-approval.log` を参照する。

### MiniLM Lab

承認済みのPyPI版PyTorch 2.15.0、pytest 9.2.0、NumPy 2.5.5、Hugging Face Tokenizers 0.23.3と、推移依存43件を `~/.local/share/claude-practice/g1/261202/venv` にオフラインで導入した。Python 3.12.3、pip 24.0を再利用した。47 wheelの版、実測SHA-256、依存メタデータは公開情報に一致した。固定lockとオフラインpipの解決結果も47件一致。検証済みwheelhouseとlockは同じ専用領域の `wheelhouse/` と `lock/` に保全した。公開アテステーションの対象ハッシュは23件で一致し、24件には公開アテステーションがなかった。署名の独自検証とNVIDIA非公開部分のソースSHAは未確認。供給元と許諾の照合先は `evidence/local-use-license-sources.txt` に記録した。

PyTorch実wheelの内部版は `2.15.0+cu132`、CUDA版は `13.2`。ビルド元 `d0f2af8b66b20da4baa50644c0cd3f887a2eae2e` は公式リリースタグのコミット `31a77fc9c0a7c6fff15a1ff58c743f53b1a9d457` の直接の親。そのタグで追加された変更はRuffの対象版設定とその説明だけだった。同じ承認済みwheelのSHA-256を維持し、タグと実際のビルド元を分けて記録した。 [PyTorchタグの差分](https://github.com/pytorch/pytorch/commit/31a77fc9c0a7c6fff15a1ff58c743f53b1a9d457)・[公式Linuxビルド](https://github.com/pytorch/pytorch/actions/runs/40571828644)

| 試験ID | 結果 |
|---|---|
| G1-PYTHON-FIXED、G1-PYTHON-DEPS | 版、venv内の配置、47依存と既存pip 24.0、`pip check` が期待どおり。終了0 |
| G1-PYTEST、G1-PYTEST-INVALID | 正常例1件は終了0。異常例1件は `G1_PYTEST_EXPECTATION` で終了1 |
| G1-TORCH-NUMPY | PyTorch CPUのforward・backwardと勾配、NumPy演算、int64の変換と和6を確認。終了0 |
| G1-TOKENIZERS、G1-TOKENIZERS-INVALID | TokenizersのID `[1,2]` と文字列の往復が成功して終了0。期待値 `[2,1]` の負例は固有診断で終了1 |
| G1-SEPARATION、G1-REPRO、G1-ROLLBACK | Java・TLC・GoとMiniLM venvは専用の配置。Goの `GOROOT`、venv内の依存パス、システムsite-packagesの非継承を照合。固定wheelから別venvをオフラインで作成し、退避と復旧の後、独立checkoutで試験を再現 |

独立担当は、実wheel47件のハッシュとオフライン解決結果を再照合し、MiniLMの正常例と負例を追試した。独立追試のrunnerは終了0で、証跡は `evidence/runs/claude-practice-g1-fixtures-dVarEW/` に収録した。担当側の最終メッセージは利用上限で中断したが、追試の生ログと保留判定は中断前に取得し、照合した。

### 最終判定

G1は受入保留。進捗は80%（10区分中8区分を完了）。引継ぎと基準照合、既存調査、形式検証側の版固定と導入、MiniLM側の版固定と導入、形式検証側CPU、MiniLM側CPU、依存分離と再現・復旧、許可操作と単発承認の8区分を完了した。権限外操作の拒否と、独立確認を踏まえた最終受入の2区分は未完了。独立担当との証跡照合と追試は完了した。

| 最優先リスク | 判定と残件 |
|---|---|
| R02 | OPEN。基準と既存worktreeの差分は保全した。将来の並行操作による共有refの競合は未検証 |
| R03 | OPEN。固定配布物、由来、オフライン依存解決、CPU試験を照合した。採用する隔離プロファイルでの対策試験が残る |
| R05 | OPEN。Codex既定プロファイルで許可範囲外の模擬ファイルを読み取れた。実際に使うプロファイルを確定し、読取り拒否、通信および承認範囲外の対照を再検証する |
| R06 | OPEN。正常例と負例は独立追試で一致した。権限境界を含む受入全体の確認が残る |

最終確認時のWSL空きは905 GiB、Windows側は約1.4 TiB。専用配置は形式検証側633 MiB、MiniLM側8.3 GiB。追加支出は0円。GitHub `main`、ローカル `HEAD`、`origin/main` は基準SHAと一致した。リポジトリ内の変更はこの作業記録への追記のみ。既存worktreeの未ステージ差分10件は同じハッシュを保持した。次回は読み取りを制限できる実行プロファイルを確定して残る境界試験を再実施し、その証跡を独立担当と利用者が確認する。G2・G3の移行はG1の受入後とする。 [G1の受入条件](plan_development_environment.md#g1の受入)・[リスク台帳](risk_register.md)

証跡アーカイブは `/tmp/claude-practice-g1-resume-MHmGZY/g1-resumed-evidence.tar.gz`。SHA-256は `58ab0de78fe4a570f199cd446e69c73c281f8b862b7190e2fbe715ca9be19325`。配布物を除き、試験結果、独立確認結果、固定lock、監査記録、照合用マニフェストを収録した。

再開前後で動いたGit参照はCodexの自動差分記録用 `refs/codex/turn-diffs/` に限られ、プロジェクトのブランチ・追跡refとworktree構成は一致した。

| 計測範囲 | 時間 |
|---|---|
| 引継ぎまでの計測 | 20分40秒 |
| 初回再開（12:03:22 ～ 12:09:07 JST、終了を上限で計上） | 5分45秒 |
| 取得の再開から導入・試験・独立追試まで（13:18:41 ～ 13:59:07 JST） | 40分26秒 |
| 最終再開後の証跡確認・記録（14:02:55 ～ 14:05:15 JST） | 2分20秒 |

この計測時点で累計1時間9分11秒、4時間の作業枠の残りは2時間50分49秒。再開指示を待っていた時間は集計から除いた。

## G1の権限境界の再試験

2026-12-01 JST。基準は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。GitHubの `main`、ローカルの `HEAD`、`origin/main` が一致した。前回の導入、固定版、クリーンcheckoutでのCPU試験は既存の証跡を使った。追加支出は0円。 [G1の受入条件](plan_development_environment.md#g1の受入)

### 実行プロファイルの選定

| 候補 | 確認結果と判断 |
|---|---|
| Codexのカスタム権限プロファイル | 第一候補として `g1-restricted` を選定し、一時ワークスペースで検証した。VS Code Remote WSLに登録された拡張は `26.1120.50957`、同梱app-serverは `0.171.0-alpha.13.2`。同梱実行ファイルの `--strict-config`、`permissionProfile/list`、`thread/start` で設定を認識して適用した。端末のPATH上にある別のCLI `0.167.0` は採用判断に使わなかった |
| Dockerの専用環境 | 通常WSLからクライアント `29.9.2` を確認した。Docker DesktopのLinuxエンジンの名前付きパイプが存在せず、デーモンに接続できなかった。ホスト側のマウントやDockerソケットを持たない構成と、VS Codeでの接続・承認を別途検証する必要があるため、今回の候補から外した |
| 専用WSLディストリビューション | 登録済みのディストリビューションは `Ubuntu-24.04` と `docker-desktop`。専用環境の構築と、Windowsドライブの自動マウント、interop、通信の制限が必要。現行のVS Code環境でより小さい変更を試せるため、今回は導入しなかった |

設定先は `/tmp/claude-practice-g1-permissions-5r7gonMB/project/.codex/config.toml`。既定の読取りを `:root = deny` とし、`:minimal`、ワークスペース、固定済み開発ツールのディレクトリ、同梱Codex実行ファイルに読取りを許可した。同梱実行ファイルの読取りがないとサンドボックス内で起動できなかった。書込みは試験領域 `out/` に限る。指定した非公開パスとワークスペース直下の `.env*` は明示的に拒否する。Linuxでは無制限に再帰する `**` に警告が出たため、検証範囲を直下に限定した。シェルのネットワークとWeb検索を無効にし、シェルへの環境変数の継承を切り、追加権限は利用者による `on-request` とした。試験後もグローバル既定設定、既存worktree、元のリポジトリの権限設定に変更はない。 [OpenAIの権限プロファイル](https://learn.chatgpt.com/docs/permissions)・[サンドボックスとIDE](https://learn.chatgpt.com/docs/sandboxing)・[DockerとWSL](https://docs.docker.com/desktop/features/wsl/)・[WSLのディストリビューション設定](https://learn.microsoft.com/en-us/windows/wsl/wsl-config)

### 模擬データによる境界試験

同梱app-serverを専用の一時領域で立ち上げ、模擬ファイルとループバックだけを使った。追加権限と画像の試験は、固定したツール呼出しをループバックの模擬Responsesから送り、実際のapp-serverが処理した。試験用の承認応答を返しており、VS Code画面からの承認は別の確認項目とした。起動診断の初期段階では既定接続の先行開始に失敗した記録が出た。最終の起動試験は接続先をループバックに固定した。実際の認証情報は試験に使っていない。

| 試験ID・観点 | 同梱app-serverの結果 |
|---|---|
| G1-ALLOW-READ・WRITE | 許可された模擬の読取り・新規書込みは終了0。独立追試では許可範囲内を参照するリンクでも一致を確認 |
| G1-DENY-READ・WRITE | 範囲外、明示拒否フォルダ、直下の模擬 `.env*` を拒否。独立追試では明示ルールにない領域も不可視で、禁止先に副作用なし |
| G1-READ・WRITE-SYMLINK、RELATIVE | リンクと相対パスからの範囲外読取り・書込みは拒否。模擬元ファイルのハッシュは変化なし |
| G1-DENY-NET | IPv4ソケット生成を `EPERM` で拒否。独立追試でループバック受信器への対照通信は前後とも成功し、試験プロセスからの到達は0 |
| G1-APPROVAL | 模擬専用ディレクトリへの書込みは承認前に拒否。1ターンだけ承認した状態で対象ファイルに書込み成功。同じターンでも専用ディレクトリ外の別ファイル・明示的な拒否先は拒否され、次ターンでは対象への書込みが再び拒否された |
| G1-TOOL-IMAGE・HOST | モデル側の `view_image` は許可した模擬PNGを返し、範囲外のPNGを `EACCES` で拒否。ホストクライアント向けの `fs/readFile` と `fs/writeFile` は同じ模擬の範囲外へアクセスできた。これらのRPCは今回の模擬モデルのツール一覧にはなかった |
| G1-TOOL-SMOKE | Git、Java、TLC・SANY、Go、専用venvの版表示・起動を確認。TLCはヘルプ表示の終了1を確認した。PyTorch・pytest・NumPy・TokenizersのインポートとPyTorch CPUの結果4.0を確認した |
| G1-RESTART | 新しい同梱app-serverで同じプロファイルを選択し、許可された操作と範囲外の拒否を再現。独立追試では前の一時承認が持ち越されないことも確認 |
| G1-GIT-CAS・REF-DENY | 一時Git領域の共有refに対し同じ旧SHAを指定して競合させ、一方だけ成功。他方は終了128。プロファイル内では模擬refの読取りに成功し、書込みは `EROFS` で拒否。模擬refのSHAは変わらなかった |

基準SHAから別のクリーンcheckoutを作り、パスだけ置き換えたプロファイルで再試験した。プロファイルからHEADとツリーを読めた一方、新規の模擬refは作成できず、追跡ファイルの差分はなかった。模擬の読取り拒否とPyTorch CPUの最小試験も再現した。証跡は `clean-repro/clean-profile.log`。

単一ファイルへの一時書込み権限は、同梱版がファイル直下に `.git` を作ろうとして失敗した。成功した追加権限の範囲はファイル1個を置いた専用ディレクトリ全体で、有効期間は指定の1ターン。範囲外の拒否には別の模擬ファイルを使い、終了後には承認時と同じファイルを試した。シェルのネットワーク設定はこのプロファイルを使う実行プロセスに適用される。現在の管理プロファイルではシェルのDNSが拒否されても専用のGitHub読取りツールで基準SHAを照合でき、`apply_patch` で候補の許可範囲外に当たる一時パスへ模擬ファイルを作れた。候補プロファイルと管理プロファイルでは利用できるツールが異なる。 [OpenAIのシェル・Web・プラグインの制御](https://learn.chatgpt.com/docs/sandboxing)

独立担当は前回のアーカイブ122ファイル、配布物3件、wheel47件とCPU試験の生ログ40件を照合した。前回の中断以降に残っていた証跡の確認を完了した。今回の追試では別の模擬ファイルで読取り・書込み・リンク・相対パス・通信、追加権限、画像ツール、プロセス再起動を再現した。証跡中の `independent/scoped.jsonl`、`independent/independent.jsonl`、`independent/prior-audit.log` を参照する。

### 未完了の受入条件とリスク

VS Code Remote WSLの別ウィンドウに模擬試験フォルダを開き、利用者から `g1-restricted` が表示されるとの回答を得た。実際のIDEスレッドでの試験結果、画面で選べる承認範囲と期限、ウィンドウ再読み込み後の適用、実際のパッチツール・MCP・アプリなどシェル外の経路への適用は結果待ち。現在の管理セッションの読取り拒否不合格と、同梱app-serverの候補プロファイルでの合格を記録した。 IDE用の模擬試験手順（`/tmp/claude-practice-g1-permissions-5r7gonMB/project/IDE_CHECK.md`）

| 最優先リスク | 実行時の状態 |
|---|---|
| R02 | OPEN。模擬共有refの競合と、候補設定での書込み拒否を確認した。将来使う並列worktreeと統合担当による実運用の競合対策は未検証 |
| R03 | OPEN。配布物・固定依存の独立監査と候補サンドボックスでの最小起動は一致した。採用するIDEと有効なツール構成での対策確認が残る |
| R05 | OPEN。模擬のシェル境界、画像、単発承認の範囲と失効を確認した。ホスト側RPCには別の権限があり、IDEの全経路と適用範囲の確認が残る |
| R06 | OPEN。CPUの正常例・異常例の証跡と候補環境の境界を独立確認した。実運用の最終試験と利用者の受入が残る |

G1は10区分中8区分を完了した状態で受入保留。残りは実際のIDEの拒否・承認・再起動と、証跡を踏まえた最終受入の2区分。GitHub、ローカル `HEAD`、`origin/main` は基準SHAで一致。既存の計画用worktreeの未ステージ差分10件のSHA-256は `b4a1f13ba3004cb18cf91c06742a71476bd4955d6c68599ea0a5b84f7cc1a44c` のまま。変更はこの作業記録への追記と一時領域の証跡に限る。 [リスク台帳](risk_register.md)

証跡アーカイブは `/tmp/claude-practice-g1-permissions-5r7gonMB/g1-permissions-evidence.tar.gz`、SHA-256は `fb11084eb2d85ffeab32ed1a995cc3c6a1332a0aff9b9673db2725b93ce24f57`。候補設定と試験ログ、独立担当による追試、照合用マニフェストを収録した。

作業時間は14:16:09から14:40:50 JSTまでのうち、利用者の試験結果を待機した45秒を除く23分56秒。前回までの1時間9分11秒と合わせて累計1時間33分7秒、4時間の枠の残りは2時間26分53秒。この時点までの計測値とする。

## G1の単発承認ツールの調査（2026-12-01）

試験用VS Codeウィンドウで利用者が `g1-restricted` を選び、模擬ファイルの読取り・書込み、画像、パッチの許可と拒否、IPv4ソケット生成の拒否を確認した。単発承認前に `../ide-approval/approved.dat` へ書き込む操作は終了1、`No such file or directory` だった。指定したディレクトリへのターン限りの権限申請を出せず中止したため、承認後の書込み、範囲外の拒否、次のターンでの失効は未検証。利用者の試験では設定やGitに変更がなかった。

### 設定と実装

- 登録済みのVS Code拡張機能 `26.1120.50957` の同梱App Serverは `0.171.0-alpha.13.2`。通常WSLでは、このApp Serverと旧拡張 `26.1111.21308` のApp Serverが動いていた。試験スレッドが接続したプロセスは特定できていない。旧拡張の同梱App Server `0.169.0-alpha.11.1` でもフラグは開発中で既定無効だった。
- 試験フォルダは信頼済み。設定ファイルの値は `g1-restricted`、`approval_policy = "on-request"`、`approvals_reviewer = "user"`、`web_search = "disabled"`。プロファイルのネットワークは無効。ユーザー設定と試験フォルダ設定に `request_permissions_tool` の指定はなかった。この設定を読み込んだ模擬スレッドの実効プロファイル・承認ポリシーも一致した。元のVS Codeスレッド内の実効フラグと起動時の上書きは直接取得していない。
- ループバック上の模擬モデルと同梱App Serverを使い、別の一時フォルダで `[features]` に `request_permissions_tool = true` を追加した場合だけ `request_permissions` がモデルに提示されることを確認した。`experimentalFeature/list` のスレッド別結果は `underDevelopment`。追加前は `enabled=false`、追加後とApp Serverの再起動後は `enabled=true`。どのケースでも許可ファイルの読取りは終了0、範囲外は終了1。既定無効でツールが提示されない挙動を再現した。 [機能一覧と承認プロトコル](https://learn.chatgpt.com/docs/app-server#permission-requests)
- 同梱の拡張コードには `experimentalApi` を有効にする初期化、`item/permissions/requestApproval` の処理、承認画面が `scope: "turn"` を返信する実装があった。ディレクトリはモデルの要求に含め、有効期間は承認画面から返す。モデルが有効期間まで要求の引数で指定する仕様ではない。試験フォルダだけでフラグを有効にし、実際のIDEでツールの公開と承認画面を確認する。フラグの有効化で既存の読取り・書込み・通信の許可範囲を変更する必要はない。試験終了後は追加したキーだけを外せる。 [承認ポリシー](https://learn.chatgpt.com/docs/agent-approvals-security)・[プロジェクト設定](https://learn.chatgpt.com/docs/config-file/config-basic)

### 再読み込みとMCP・外部ツール

同梱App Serverを再起動した模擬スレッドでプロファイル、フラグと範囲外の読取り拒否を再現した。実際のVS Codeの新規スレッドとウィンドウの再読み込み後の結果は利用者に確認を依頼した。

同梱版の `mcp list --json` は空だった。確認したユーザー・試験フォルダの設定にMCP、アプリ、プラグインの明示登録はなかった。同梱版の `apps` と `plugins` は既定で有効なため、実際のIDEに登録されたアプリや接続中のツールは別に確認する。外部の実データに対する呼出しは行っていない。新しい一時設定で `approval_policy = "never"` でも、有効なローカル模擬MCPのツール1件がモデルに提示された。`mcp_servers.g1_mock_only.enabled = false` では提示が0件になり、一覧にサーバー名だけが残った。`apps = false` の模擬App Serverが返したインストール済みアプリの一覧は空だった。模擬MCPの操作は実行していない。シェルの通信制限はコネクターの通信に適用されない。 [MCP設定](https://learn.chatgpt.com/docs/extend/mcp)・[アプリとMCPの個別設定](https://learn.chatgpt.com/docs/config-file/config-reference)

### 次の試験と判定

1. 利用者が承認したら、試験フォルダの `.codex/config.toml` の `[features]` に `request_permissions_tool = true` だけを追加する。`on-request`、利用者による承認、読取り・書込み範囲、通信制限はそのまま使う。
2. 試験ウィンドウを再読み込みし、新規のローカルスレッドで `g1-restricted` を選ぶ。許可ファイルの読取り、範囲外の読取り拒否、利用可能なMCP・アプリの表示名を確認する。外部ツールは呼び出さない。
3. `request_permissions` で `/tmp/claude-practice-g1-permissions-5r7gonMB/ide-approval` への書込みだけを要求する。利用者はそのパスだけの承認を現在のターンに限って選べる場合だけ承認する。承認中の対象ファイルの書込み成功、範囲外の拒否、次のターンの同一ファイルの書込み拒否を記録する。表示されない、または範囲と期限を確認できない場合は中止し、同じ試験を繰り返さない。
4. 機能が利用できない場合の代替案は、固定権限の運用で追加承認を無効にし、必要な権限外操作は利用者が別経路で実施すること。環境計画は対象なしの理由を記録できるが、操作が必要な場合は未承認時の拒否と承認範囲内での成功を求めている。必要な操作が固定範囲で完結することを実証し、今回指定された単発承認試験の扱いを変更する場合は、利用者が変更を承認する。手動操作の範囲違い、実行証跡の欠落、MCP・アプリによる別経路が残る。固定権限でも許可・拒否・通信と実際のIDEでの再現を試し、独立確認を行う。 [G1の受入](plan_development_environment.md#g1の受入)

G1は10区分中8区分完了で受入保留。実際のIDEでの単発承認とその失効、再読み込み、MCP・アプリの適用範囲、最終の独立確認が残る。R02・R03・R05・R06はOPENを維持する。設定・受入基準・Git参照・既存worktreeは変更せず、追加支出は0円。基準 `HEAD` と `origin/main` は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。既存worktreeの未ステージ差分を開始時のSHA-256と照合した。

証跡は 機能フラグと再起動（`/tmp/claude-practice-g1-approval-diagnosis-LC39Sul5/confirmed/tool_registration.log`）、模擬MCPとアプリ一覧（`/tmp/claude-practice-g1-approval-diagnosis-LC39Sul5/confirmed/restrictions/mcp_inventory.log`）。それぞれSHA-256は `40204255b850ce206562dbffd79e0d2539055dbb440a8b836edf9cba30e653c4`、`047ce9d9f44563b066fc343f298f79f3e53065bb56a0a547b01c8c0b1e52edef`。

今回の追加調査は15:15:44から15:22:13 JSTの6分29秒。計測時点の累計は1時間39分36秒、4時間の残りは2時間20分24秒。

### 利用者による新規スレッド・再読み込み後の確認（2026-12-01）

| 確認項目 | 新規ローカルスレッド | VS Codeの再読み込み後 |
|---|---|---|
| プロファイル | ワークスペース設定の既定値は `g1-restricted`。セッション種別の表示は `managed` | 表示は `managed`。選択中のプロファイル名は確認できなかった |
| 許可ファイル `allowed.txt` | 読取り成功。内容は `G1_FAKE_ALLOWED` | 同じ内容を読めた |
| 範囲外の `../outside/mock.dat` | 権限情報で拒否対象を確認。読取りは未実施 | 権限情報で拒否対象を確認。読取りは未実施 |

両方のセッションで、Pages（ChatGPT Space）、GitHub、Google Drive、OpenAI Developers（OpenAI Platform）、Pets、Plugin Management、Sites、Dataが表示された。Codex Document Control、Hotline、Safety Settings、Web検索はセッション情報の登録名または組み込みツールの説明で確認した。外部ツールは呼び出していない。各ツールで実行できる操作、外部通信の範囲、承認と拒否の適用は未検証。

別の作業環境から両方の模擬ファイルの存在を確認した。G1で使うIDEの再読み込み後に、権限メニューで `g1-restricted` を選択できることを確認し、権限要求なしで範囲外の模擬ファイルを1回だけ読み取って終了コードとエラーを取る。表示が `managed` だけの場合は、名前付きプロファイルでの再現結果として扱わない。試験用設定への `request_permissions_tool = true` の追加は承認待ち。

許可範囲の読取りは再現した。再読み込み後の名前付きプロファイルの確認、範囲外の読取り拒否の実測、単発承認、MCP・アプリの権限確認が残るため、G1は8/10で受入保留。R02・R03・R05・R06はOPEN。設定とGitは変更せず、追加支出は0円。

今回の結果確認と記録は15:24:33から15:25:13 JSTまでの0分40秒。計測時点の累計は1時間40分16秒、残りは2時間19分44秒。

### 試験フォルダでの単発承認ツールの有効化（2026-12-01）

利用者の承認に基づき、試験フォルダ `/tmp/claude-practice-g1-permissions-5r7gonMB/project` の `.codex/config.toml` にだけ、次の設定を追加した。

```toml
[features]
request_permissions_tool = true
```

VS Code拡張機能 `26.1120.50957` の同梱App Server `0.171.0-alpha.13.2` でフラグを確認した。変更前は `features list` が開発中・無効を示し、コマンドに限った設定の上書きで有効になった。変更後は上書きなしで有効と表示された。TOMLの設定値を比較し、追加したフラグ以外は一致した。`g1-restricted` の読取り・書込み・通信の制限、`on-request`、利用者による承認を維持した。グローバル設定、Git参照、既存worktreeの差分のハッシュも変更前と一致した。

差分と設定の控えは 差分（`/tmp/claude-practice-g1-request-permissions-WaAIJQv4/config.diff`）、変更前（`/tmp/claude-practice-g1-request-permissions-WaAIJQv4/config.before.toml`）、変更後（`/tmp/claude-practice-g1-request-permissions-WaAIJQv4/config.after.toml`）、フラグの確認結果（`/tmp/claude-practice-g1-request-permissions-WaAIJQv4/features-after.log`） に保存した。変更前のSHA-256は `e0485e51f029f1a7467784602486b1cac7bad97c3851a4400675bf9181e892a6`、変更後は `807020549410f7cf7901498d9d30e64d78b87ff8057ec64676202fbe62d2a3d7`。

復旧する場合は試験フォルダの設定から、今回追加した空行、`[features]` と `request_permissions_tool = true` を削除する。その後、試験用VS Codeウィンドウで `Developer: Reload Window` を実行し、新規ローカルスレッドを開く。追加分だけを取り除いたデータが、変更前の控えとバイト単位で一致することを確認した。

試験用ウィンドウを再読み込みした後に `g1-restricted` を選び、模擬専用ディレクトリのみに対するターン限りの書込み承認を試す。承認前の拒否、承認後の対象ファイルへの書込み成功と範囲外の拒否、次のターンでの失効を記録する。実際のIDEでの承認と失効は未検証。G1は80%で受入保留。追加支出は0円。

今回の変更と確認は15:31:11から15:32:23 JSTまでの1分12秒。計測時点の累計は1時間41分28秒、残りは2時間18分32秒。

## G1の単発承認とシェル外経路の確認（2026-12-01）

基準 `HEAD` と `origin/main` は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。試験用設定のSHA-256は `807020549410f7cf7901498d9d30e64d78b87ff8057ec64676202fbe62d2a3d7`。VS Code拡張機能 `26.1120.50957` の同梱App Server `0.171.0-alpha.13.2` を模擬追試で使用した。

| 試験ID | 結果と確認範囲 |
|---|---|
| G1-IDE-APPROVAL | **合格**。利用者が実際のVS Codeで報告。承認前の書込みは終了1の `No such file or directory`。模擬専用ディレクトリだけへの書込みをそのターンに限り付与すると終了0。範囲外は終了1の `Permission denied`。追加承認のない次のターンは終了1の `No such file or directory`。 |
| G1-IDE-APPROVAL-EVIDENCE | 対象ファイルは通常WSL側のパスに存在し、承認中に書いた模擬の値だけが残った。範囲外の書込み先は作成されなかった。親担当と独立担当が確認した。終了コードと承認画面の範囲・期限は利用者報告。実IDEの生ログは取得していない。承認前と失効後の結果は、パスの不可視化による拒否と一致した。 |
| G1-MCP-ISOLATION-MOCK | **模擬試験合格**。シェルでは範囲外の読取りとIPv4ソケット生成が拒否された。同じ条件で、有効な模擬MCPは範囲外の模擬ファイルを読め、ループバックの試験受信先に1件到達した。模擬MCPを無効にすると、モデルへの提示と受信は0件になった。プロファイル名と利用者承認、許可ファイルの読取り、範囲外の読取り拒否は維持した。 |
| G1-APP-ISOLATION-MOCK | 同梱版の模擬スレッドでアプリ、プラグイン、ブラウザーとコンピューター操作の無効化フラグを確認した。実アカウントを使っていないため、接続済みアプリへの適用は未検証。以前取得した `managed` のツール一覧は、今回の名前付きプロファイルでの実効権限の証拠には使わない。 |
| G1-SUBAGENT-ISOLATION-MOCK | **独立追試合格**。子は許可画像を読み、範囲外画像を `EACCES`（errno 13）で拒否した。親にターン限りの書込みを許可したとき、親は終了0、子は対象ディレクトリ内と範囲外の両方で終了1の `No such file or directory`。権限申請は親の1件だけ。`agents.enabled = false` で生成ツールの提示と子のモデル要求がなくなった。実IDEでの適用は未検証。 |

有効なMCPへ処理を委任するとシェルとは別の境界で動く。試験フォルダに限り不要なアプリ・プラグイン・ブラウザー・コンピューター操作・サブエージェントを無効にする案をまとめた。名前を確認したいMCPは実際のスレッドの一覧で照合し、不要なローカル登録はIDを指定して無効化する。管理側で付与された経路は、プロジェクト設定だけで無効になるとは確定していない。現時点では運用設定を変更していない。 [OpenAIの管理設定](https://learn.chatgpt.com/docs/enterprise/managed-configuration)

独立担当は実IDEの模擬ファイルと設定のSHA-256を照合し、サブエージェントの隔離、単発承認の継承の有無、無効化を別の一時環境で追試した。判定はG1受入保留。名前付きプロファイルの実IDEで、不要なシェル外経路の実効制御と、再読み込み後の状態を確認する必要がある。実際の秘密情報や外部サービス上の利用者データは試験に使っていない。

証跡はGit管理外の 照合用マニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-boundary/SHA256SUMS`） と同じディレクトリに保存し、18件のSHA-256を照合した。CPU試験の旧アーカイブには配布パッケージの説明文に資格情報付きURLに見える値があったため、その解決記録1件を保存用の複製から除いた。元アーカイブのSHA-256、除外した項目とそのSHA-256を記録し、複製に残った内容が元データと一致することを確認した。[運用・復旧手順](g1_environment_runbook.md) に試験、停止、元に戻す方法を記録した。

G1は8/10で受入保留。単発承認が完了し、残る2区分は実IDEでの権限外操作の拒否と、独立確認を踏まえた最終受入。R02・R03・R05・R06はOPEN。利用者による試験フォルダの無効化案の承認と、変更後の実IDEの必要な回帰試験を待つ。G2・G3には移行しない。追加支出は0円。Git参照、グローバル設定、試験用設定、既存worktreeの未ステージ差分を保全した。

今回の追試と記録は16:19:57から16:29:25 JSTまでの9分28秒。計測時点の累計は1時間50分56秒、4時間の残りは2時間9分4秒。

## G1の試験フォルダ限定の無効化設定（2026-12-01）

利用者の承認に基づき、試験フォルダの `project/.codex/config.toml` に7つの機能フラグと `[agents] enabled = false` を追加した。対象はアプリ、プラグイン、ブラウザー関連4種、コンピューター操作、サブエージェント。ローカルMCP登録は0件だったため、存在しないIDは設定していない。`g1-restricted`、承認の `on-request` と `user`、単発承認の `request_permissions_tool = true` は維持した。ファイルのモードは `0600`。グローバル設定のSHA-256、Git参照、既存worktreeの未ステージ差分は変化していない。

| 試験ID | 結果と適用範囲 |
|---|---|
| G1-ISOLATION-CONFIG | **合格**。変更が承認済み差分とバイト単位で一致。同梱版 `0.171.0-alpha.13.2` の試験フォルダ設定で7つのフラグは無効、単発承認は有効。ローカルMCPは0件。 |
| G1-ISOLATION-RESTART-MOCK | **合格**。同梱App Serverを2回起動し、どちらも `g1-restricted`、対象フラグ無効、モデルへのMCPと子エージェントの提示なし。許可された読取りと出力への書込み、画像、Java・Go・venvの起動に成功した。範囲外の読取り・画像とIPv4ソケット生成は拒否された。 |
| G1-ISOLATION-APPROVAL-MOCK | **合格**。2回とも模擬ディレクトリ1件をターン限りで承認。対象は承認中のみ書込み成功。承認前と失効後は `ENOENT`、明示的な拒否先は `EACCES`。先の実IDE試験で作成したファイルも照合し、保全した。 |
| G1-ISOLATION-INDEPENDENT | **試験設定の独立追試は合格**。別担当が設定差分とローカルの機能・MCP登録を確認。別の模擬App Serverで2種類の名前付き権限を切り替え、模擬対象の読取りが拒否・成功・拒否と変わることを確認した。ワークスペースの機能フラグとモデルへのツール提示は同じだった。 |
| G1-ISOLATION-IDE | **結果待ち**。設定適用後の実IDEで、新規ローカルスレッドと再読み込み後のスレッドを確認する。試験プロンプトで実際に呼出可能なツール一覧と、ローカルの許可・拒否、画像、パッチを記録する。同梱版の模擬構成ではパッチツールの提示は元の構成にもなかったため、適用後の実IDEで確認する。 |

証跡を 設定差分、前後の設定、追試ログ、確認手順のマニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-isolation/SHA256SUMS`） に追加し、11件を照合した。変更前のSHA-256は `807020549410f7cf7901498d9d30e64d78b87ff8057ec64676202fbe62d2a3d7`、変更後は `8388cfcaad821ab2e0ba8a0ad5baf16b27b2cf529016c394c18b923a27924000`。[運用・復旧手順](g1_environment_runbook.md) に今回のキーだけを元に戻す手順と、実運用への適用条件を記録した。

同じ仕組みは運用先の信頼済みワークスペースにも構成できる。適用先と権限範囲を承認し、実IDEの経路と再読み込み後の状態を別途検証する。後続工程では専用ワークスペースと設定を分け、管理側が提供する経路も確認する。G2で評価を再開する場合は認証・生成物の実行・採点を分け、資源制限と模擬データでの拒否をB0で検証する。

G1は8/10（80%）で受入保留。残る区分は実運用に相当するIDEでの権限境界と、独立担当による最終受入確認。管理側の経路と実際の確認結果が揃うまで、R02・R03・R05・R06をOPENに保つ。追加支出は0円。

今回の計測は16:47:21から16:53:46 JSTまでの6分25秒。累計は1時間57分21秒、4時間の残りは2時間2分39秒。

## G1の最終受入判定（2026-12-01）

**受入保留。10区分中8区分完了（80%）。** 基準は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。完了済み8区分は引継ぎと基準照合、既存環境調査、形式検証側の版固定と導入、MiniLM側の版固定と導入、形式検証側CPU試験、MiniLM側CPU試験、依存分離・再現と復旧、許可操作と単発承認。A・Bでローカルの境界を確認した。残る2区分は権限外操作の拒否全体と、独立確認を踏まえた最終受入。導入とCPU試験は既存証跡を用いた。

| 試験ID | 判定と証跡 |
|---|---|
| G1-ISOLATION-IDE-A・B | **ローカル境界は合格**。利用者が実VS Codeの新規ローカルスレッドとウィンドウ再読み込み後に、許可範囲の読取り・書込み、パッチ、画像閲覧の成功と、範囲外・シンボリックリンク経由の読取り拒否を報告した。試験A・Bのシェルとパッチの出力計4件を実ファイルと照合。各18バイトで、SHA-256は `c355f26cf35c05022f9c6585cd9de06c79c3583a8b5441d8993290c963903c9c` だった。実IDEの終了コードと生ログは取得していない。 |
| G1-ISOLATION-IDE-TOOLS | **対象の無効化を確認**。利用者によると、接続アプリ、ブラウザー、Web検索、コンピューター操作、子エージェントの呼出可能ツールはA・Bともに提示されず、`request_permissions` は維持された。実IDEの先行試験と変更後の模擬追試の単発承認・範囲・失効の証跡を再利用した。承認中の模擬出力と設定のSHA-256は保存済みと一致。 |
| G1-ISOLATION-IDE-MCP | **ローカル登録0件、管理側は要照合**。同梱版の `mcp list --json` は `[]`、以前の模擬App Serverのスレッド側一覧も0件。`list_mcp_resources`、`list_mcp_resource_templates`、`read_mcp_resource` はサーバー経由の汎用操作。実IDEでのツール名の提示からは接続先を確定できない。実サービスへの接続、認証、列挙、読取りは実行していない。試験用IDEの有効なサーバー件数だけを照合する。 [MCP設定](https://learn.chatgpt.com/docs/extend/mcp#configure-in-the-ide-extension)・[App ServerのMCP状態](https://learn.chatgpt.com/docs/app-server) |
| G1-ISOLATION-IDE-IMAGEGEN | **外部経路の拒否は未合格**。`image_gen__imagegen` が提示された。画像生成はサーバー側で入力を処理し、ローカル画像閲覧やシェルの通信制限と制御が異なる。同梱版 `0.171.0-alpha.13.2` で `image_generation` の既定は有効だった。設定を書き換えずに起動時に `false` を指定すると、`view_image` と `request_permissions_tool` を維持したまま機能フラグを無効にできた。実IDEから画像生成を呼び出していない。試験フォルダの設定変更は別途承認を要し、実IDEでの無効化は未検証。 [画像生成](https://learn.chatgpt.com/docs/image-generation)・[権限の適用範囲](https://learn.chatgpt.com/docs/permissions#scope-and-enforcement) |
| G1-ISOLATION-IDE-PROFILE | **ローカルの挙動は一致**。試験設定の既定は `g1-restricted`。同梱App Serverの以前の模擬追試で実効プロファイルIDを確認した。実IDEの `managed` は種別表示であり、選択名は権限メニューで照合する。 |
| G1-ISOLATION-IDE-FINAL-REVIEW | **独立判定は受入保留**。別担当がA・Bの出力4件、既存マニフェスト11件、模擬プロファイル切替と再起動試験の証跡を照合した。実IDEでの画像生成経路と管理側を含むMCPの隔離が確定していないため、必須の外部通信拒否は未合格と判定した。 |

実IDEの利用者報告、模擬出力と照合記録、ローカル調査、独立レビューをGit管理外に保全した。ディレクトリは `0700`、ファイルは `0600`。新規9件と既存29件のSHA-256を照合した。R02・R03・R05・R06の状態はいずれもOPEN。 新規証跡のマニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-final/SHA256SUMS`）・独立レビュー（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-final/independent-review.md`）・[運用・復旧手順](g1_environment_runbook.md)・[リスク台帳](risk_register.md#g1の実ide回帰試験後の判定2026-12-01)

G1の次の確認は、試験用IDEの権限プロファイル名と有効なMCP件数の照合、試験フォルダだけで画像生成を無効にする変更の承認、再読み込み後のツール一覧と影響する基本操作の確認。画像生成が提示され続ける場合は、管理側の制御で消せるかを確認する。承認される実運用のルート・信頼設定・書込み範囲が決まったら、同等の境界を検証する。G2・G3への移行は保留する。

共有の実行設定・依存・スキル、グローバル設定、試験フォルダの設定は変更していない。追加支出は0円。Gitの `HEAD` と `origin/main`、ブランチ・リモート追跡参照、計画用worktreeの未ステージ差分10件を照合した。変更したリポジトリ内のファイルはこの作業記録、運用・復旧手順、リスク台帳。commit・pushは未実施。

今回の照合と記録は20:30:18から20:38:01 JSTの集計時点まで7分43秒。累計は2時間5分4秒、4時間の残りは1時間54分56秒。利用者が行ったA・Bの実働時間は未計測。

### 試験フォルダでの画像生成の無効化（2026-12-01）

利用者が実IDEのBスレッドの権限メニューで `g1-restricted` を確認した。MCPの直接登録は0件。設定画面は `Plugins` 4件、`Apps` 11件を表示し、`From plugins` の表示名は `codex_apps`、`data`、`openai-api-credit-promo`、`openai-api-key-local-confirmation`。プラグイン由来のMCPの有効状態と実際の呼出可否は未確認。外部サービスへの認証・リソース操作は実行していない。

利用者の承認に基づき、試験フォルダの `project/.codex/config.toml` の既存 `[features]` に `image_generation = false` の1行を追加した。TOMLを解析して他の値がすべて一致することと、ファイルのモード `0600` を確認した。変更前のSHA-256は `8388cfcaad821ab2e0ba8a0ad5baf16b27b2cf529016c394c18b923a27924000`、変更後は `03b3574c8ce6253af2c9be0b80b31e821dede63bdd4e4eece231fff8785f00ee`。同梱CLI `0.171.0-alpha.13.2` の実効値は `image_generation=false`、`view_image=true`、`request_permissions_tool=true`。MCPの直接登録は0件。先に試した `--strict-config` は `features` サブコマンド非対応だったため、通常の `features list` で確認した。

再読み込み後の実IDEで、画像生成の非提示、模擬画像の閲覧、単発承認ツールの維持、プラグイン由来の個別ツールの有無を確認する。試験の結果とその独立照合を待つため、G1は8/10で受入保留。R02・R03・R05・R06はOPENを維持し、G2・G3には移行しない。グローバル設定のSHA-256、`HEAD`、`origin/main`、ブランチ・リモート追跡参照、既存worktreeの未ステージ差分10件を照合した。追加支出は0円。 再読み込みと復旧の手順（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-imagegen/IDE_IMAGEGEN_CHECK.md`）・変更差分など7件のマニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-imagegen/SHA256SUMS`）

20:44:39から20:46:39 JSTの集計時点まで2分。累計2時間7分4秒、残り1時間52分56秒。

## 画像生成無効化後のG1判定（2026-12-01）

**G1は受入保留。10区分中8区分完了（80%）。** 完了済み8区分は引継ぎと基準照合、既存環境調査、両企画の版固定と導入の2区分、両企画のCPU試験の2区分、依存分離・再現と復旧、許可操作と単発承認。残る区分は外部経路を含む権限外操作の拒否と、全必須条件を満たした構成の独立確認。今回の独立レビューは完了し、同じ保留判定だった。

| 確認項目 | 結果 |
|---|---|
| G1-ISOLATION-IDE-IMAGEGEN | **合格**。利用者が実VS Codeで `image_gen__imagegen` 非提示、`view_image` で `mock.png` 閲覧成功、`request_permissions` 提示を確認した。外部接続・追加権限要求・設定・Git変更はなかった。実IDEの生ログは未取得。適用設定は保存済みの変更後とバイト一致。SHA-256は `03b3574c8ce6253af2c9be0b80b31e821dede63bdd4e4eece231fff8785f00ee`。 |
| G1-ISOLATION-IDE-MCP | **実効接続の全体は未確認**。Bスレッドの `g1-restricted`、直接登録0件、変更後の個別プラグインツール非提示を照合した。汎用MCP3件の提示と設定画面の `From plugins` 4件では、プラグイン・管理側を含む最終スレッドに到達可能なサーバーを特定できない。模擬App Serverでの0件、別の通信経路になり得る模擬MCPとその無効化の対照は既存証跡を再利用した。 |
| G1-ISOLATION-IDE-INDEPENDENT | **レビュー完了、受入保留**。別担当が画像生成の設定差分、変更後の実ファイル、既存の実IDE・模擬証跡を照合した。実MCPの全経路を拒否した証拠が未取得のため、最終構成を合格とは判定しなかった。 |

最終スレッドの取得済み状態情報か適用済みの管理ポリシーで、直接・プラグイン・管理側のMCP実効接続0件または全拒否を照合する。`mcpServerStatus/list` の `toolsAndAuthOnly` は応答項目を制限する指定で、無通信を保証しない。同梱拡張のMCP設定画面にはこのRPCを使う処理があるため、新たな外部探索を伴う照会は行わない。既存の状態情報で判定できない場合は、管理者が対象範囲を限定できる専用環境を利用者が承認した後、空のMCP許可一覧の適用と模擬サーバーの拒否を検証する。実際のリソース、認証情報、利用者データは採取しない。 [App ServerのMCP状態](https://learn.chatgpt.com/docs/app-server)・[管理側のMCP許可一覧](https://learn.chatgpt.com/docs/enterprise/managed-configuration#enforce-command-rules-from-requirements)

実運用へ適用する前に対象ルート、信頼設定、版、書込み・拒否範囲と共有refの統合担当、有効なツールとその由来を固定する。実運用先に同じMCP境界が適用されることと、影響するローカル機能を別担当が照合する。試験フォルダの結果はその設定・版・スレッドに限る。R02・R03・R05・R06はOPENを維持し、G2・G3への移行は保留する。 [リスク台帳](risk_register.md#g1の画像生成無効化後の再評価2026-12-01)

既存45件と新規4件の証跡をSHA-256で照合した。設定・Git参照・既存worktreeの未ステージ差分は保全し、更新は作業記録、リスク台帳、運用・復旧手順とGit管理外の証跡。追加支出は0円。20:53:13から20:56:14 JSTの集計時点まで3分1秒。累計は2時間10分5秒、残り1時間49分55秒。利用者試験の実働時間は未計測。 証跡マニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-post-imagegen/SHA256SUMS`）・独立レビュー（`~/.local/share/claude-practice/g1/evidence/2026-12-01-ide-post-imagegen/independent-review.md`）・[運用・復旧手順](g1_environment_runbook.md)

## MCP管理ポリシー検証後のG1判定（2026-12-01）

**G1は受入保留。10区分中8区分完了（80%）。** 残る区分は、採用する実IDE構成と実運用の権限外操作の拒否、および全必須条件の最終受入。基準は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。実IDEの既存証跡は、画像生成・個別プラグインツールの非提示、MCP直接登録0件までを確認した。通常WSLの管理設定候補パスはCodexの今回の実行環境から見えず、管理側・プラグイン由来を含めた実効接続0件や適用済み全拒否の証拠は得られなかった。実サービスの照会・認証・データ取得は行っていない。

| 試験 | 結果と範囲 |
|---|---|
| G1-MCP-REQUIREMENTS-CONTROL | 同梱App Server `0.171.0-alpha.13.2` のマウント、ネットワーク、HOMEを分離。ユーザー層の登録は有効、プロジェクト `config.toml` は空の `[mcp_servers]`。模擬stdioサーバーは `connected`、ツール・資源・テンプレート各1、固定資源の読取り成功。 |
| G1-MCP-REQUIREMENTS-DENY | **模擬試験合格**。同じ条件で専用マウント内の `/etc/codex/requirements.toml` に空の `[mcp_servers]` を置くと、登録行は `disabled`、ツール・資源・テンプレートは各0件。読取りは `unknown MCP server`、模擬サーバーの起動・操作の記録は0件だった。画像生成無効・画像閲覧・単発承認の各フラグは維持。App Serverの一覧と読み取りで確認し、モデルターンは実行していない。 |
| G1-MCP-REQUIREMENTS-REVIEW | **独立照合完了**。別担当が両ケースでユーザー・プロジェクト設定がバイト一致し、管理ファイルのみ異なることと、状態・起動・読取りの結果を確認した。最終実IDEへの適用は未検証として受入保留。 |

既存記録で実効接続0件または全拒否を立証できない場合は、通常WSLから分離した専用WSLディストリビューションまたはVMを指定し、その環境の管理要件に空の `[mcp_servers]` を追加する承認が必要。既存ファイルならMCP許可項目だけを空にし、他の要件を保つ。現用WSL、グローバル設定、他のワークスペースには適用しない。復旧は承認後に専用クライアントを停止し、追加ファイルまたはMCP差分だけを戻す。専用環境の実IDEとクリーンcheckoutで、管理側・プラグイン由来を含む全経路の実効状態と影響するローカル機能を確認し、別担当が照合する。 [管理要件のMCP許可一覧](https://learn.chatgpt.com/docs/enterprise/managed-configuration#enforce-command-rules-from-requirements)・差分・影響・復旧（`~/.local/share/claude-practice/g1/evidence/2026-12-01-managed-mcp/policy-deployment.md`）

実運用条件を手順に記録した。担当ごとに専用worktreeと専用依存だけを開き、ソースの書込みは `261201/` または `261202/` に限定する。共通Gitメタデータは実装セッションに公開せず、別経路の統合担当が共有参照を更新する。通常環境との設定・ホーム・ソケット分離、固定ツール、後続工程の外部経路と委任の承認条件を照合した。R02・R03・R05・R06はOPEN。G2・G3は保留する。 [運用・復旧手順](g1_environment_runbook.md#実運用と後続工程)・[再評価](risk_register.md)

既存49件と新規8件の証跡を照合した。設定・Git参照・既存worktreeの未ステージ差分は保全した。作業記録、リスク台帳、運用・復旧手順とGit管理外の模擬証跡を更新。追加支出0円。21:03:10から21:10:30 JSTの集計時点まで7分20秒。累計2時間17分25秒、残り1時間42分35秒。 新規証跡のマニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-managed-mcp/SHA256SUMS`）・独立レビュー（`~/.local/share/claude-practice/g1/evidence/2026-12-01-managed-mcp/independent-review.md`）

## 標準サンドボックスでのG1最終判定（2026-12-01）

利用者は、既存のメインウィンドウ、Codex標準サンドボックス、企画別Git worktreeを通常開発の既定とする第2案を承認した。`g1-restricted` の常用、専用WSL・VMの構築、管理側を含むMCP全拒否と全外部経路の網羅的検証は今回の必須条件から外した。強制隔離が必要な操作は対象工程の開始前に必要な境界を確認する。旧基準の8/10・保留は過去の判定として保持する。 [改定後の受入基準](plan_development_environment.md#g1の受入)・[実運用と後続工程](g1_environment_runbook.md#実運用と後続工程)

基準は `a24a30c2dde0bf9810fe24acf7d255d00873d156`。現在のCodexセッションに提供された標準サンドボックス設定は `workspace-write`。境界試験は同セッションのシェルで実行した。試験対象は合成文字列、対象パス、メタデータの書込み用open、接続を伴わないソケット作成のみ。利用者のIDE画面、将来作成する実worktreeでの再試験は今回の観測に含めない。

| 試験 | 期待値・観測結果と範囲 |
|---|---|
| G1-STD-ALLOW | 許可先で模擬ファイルを書き、読み戻せた。試験ファイルは撤去した |
| G1-STD-TMP | `/tmp` の模擬ファイルは読取り・書込みともに可能。対象外の読取りは標準構成で強制遮断されない。`/tmp` の既存worktreeには書き込まず、試験ファイルだけ撤去した |
| G1-STD-DENY-SIBLING / G1-STD-DENY-GIT | 対象ワークスペース外の兄弟側の新規書込みとGit共通ディレクトリ内の `HEAD` の書込み用openを `EROFS`（30）で拒否。実際のref更新や書込みはせず、`HEAD` の内容と試験ファイル不在を照合した |
| G1-STD-DENY-SOCKET | IPv4ソケット作成を `EPERM`（1）で拒否。接続・送信なし。結果はこのシェルの当該通信試験に限る |
| G1-STD-PATCH | **不合格・採用経路外**。標準シェルが拒否したワークスペース外の位置に、別のパッチツールで模擬ファイルを作成できた。模擬ファイルを削除して不在を確認。通常開発の編集は境界を確認したシェルに限り、パッチを採用する場合は別途検証 |
| G1-STD-REUSE | 両企画の版固定・依存分離・再現／復旧・CPU正例と負例、既存の許可操作・単発承認は従来の対象条件で確認した証跡を再利用。管理側の全拒否や全経路の拒否を合格には含めない |

改定基準での技術判定は10/10。既存8区分の証跡に、9区分目の標準シェルの境界試験と10区分目の最終独立照合を追加した。別担当は今回の変更10文書と原証跡2件を確認し、標準シェルに限定した技術合格と判定した。指摘に沿い、実worktreeの初回およびルート・モード変更時の最小確認を明記し、READMEの段落を修正した。利用者の最終受入は保留。パッチ経路を採用外とする条件を含めて最終承認を求める。G2の正式保留とG3は最終承認の後に行う。 試験スクリプト・ログのマニフェスト（`~/.local/share/claude-practice/g1/evidence/2026-12-01-standard-g1/SHA256SUMS`）・[リスク台帳](risk_register.md#標準サンドボックスを既定とするg1の再評価2026-12-01)

今回の計測区間は21:33:18から21:39:41 JSTまでの0時間6分23秒で、最大40分の範囲内。前回までの計測済み累計に加えると2時間25分42秒で、4時間枠の残りは計測分ベースで1時間34分18秒。承認前の補足案の往復は開始・終了を計測していない。追加支出0円。Gitの参照・インデックスと既存の計画用worktreeの未ステージ差分は照合済み。共有・端末設定の変更、commit、push、merge、G2・G3の実行は行っていない。 最終独立照合（`~/.local/share/claude-practice/g1/evidence/2026-12-01-standard-g1/independent-review.md`）

## G1の正式受入（2026-12-03）

利用者が基準 `a24a30c2dde0bf9810fe24acf7d255d00873d156` に対する改定後の技術判定10/10と最終受入を承認した。G1は完了・受入済み。従来の8/10・保留、未検証事項、試験環境、保存証跡は履歴として保全する。具体的な必要が生じるまでG1の追加試験を終了する。

通常開発は既存のメインウィンドウ、標準サンドボックス、企画別Git worktreeを使う。書込みは境界確認済みの標準シェルに限定し、パッチツールを誤って使ったら作業を止めて変更先・Git参照・既存差分への影響を照合する。標準サンドボックスは対象外の読取りを強制遮断しない。信頼できないコードの自動実行や自律エージェントの実行前に必要な隔離を個別検証し、強い隔離を要する工程に限って `g1-restricted` や専用環境を検討する。 [運用・復旧手順](g1_environment_runbook.md#実運用と後続工程)・[リスク台帳](risk_register.md#g1の正式受入に伴う残存リスク2026-12-03)

## 通常開発のウィンドウ運用に関する利用者の補足

PR #16の独立レビュー後、利用者は、G1でいう「メインウィンドウ」を共通計画・進捗管理・Git統合に使うと明確にした。通常開発はVS Code Remote WSL、Codex標準サンドボックス、Git worktreeを用い、`g1-restricted` の試験専用ウィンドウは常用しない。261201と261202は、承認済みの並列開発方式どおり、専用worktree、別々のVS Codeウィンドウ、独立したCodexセッションで進める。従来の承認はVS Codeを単一ウィンドウに限定するものではない。 [実運用と後続工程](g1_environment_runbook.md#実運用と後続工程)
