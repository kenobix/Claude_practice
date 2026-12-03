# 開発環境・スキルの導入計画

2026-11-29のGitHub既定ブランチを固定して配布物を調査した。下表のリンクは調査版であり、実際の導入版はその時点の既知の問題・利用条件を確認して選ぶ。G0でプロジェクト・利用者・プラグイン同梱の各スコープを分け、クライアントの版、起動場所、認識した名前を記録する。`skills-lock.json` が記録するのはfrontend-designのみ。基準main `f3c3bbd…` にはyomiyasuも同梱し、Claude用リンクが同じ実体を参照する。remotion-best-practicesは260402配下の個別導入。グローバルな導入状態はセッションで見える範囲以外は未確認。

## G0で確認した実機環境

以下は利用者が通常のVS Code Remote WSLターミナルで実測し、G0で確認した値。Codex実行環境の観測値とは区別する。WSLのメモリ割当、CPU利用構成、Windows・WSLのストレージ割当は現在の設定を維持する。

| 項目 | 通常WSLでの利用者実測 | 判定・扱い |
|---|---|---|
| OS・CPU | Windows 11 build 10.0.26300.9974、Ubuntu 24.04.5 LTS、WSL2 kernel 6.18.58.1-microsoft-standard-WSL2、Ryzen 7 7700・16論理CPU | WSL2・CPUを確認済み |
| メモリ | 物理32 GB、WSL割当15 GiB、使用1.3 GiB、available 13 GiB、swap 4 GiB・使用0 | 15 GiB・16論理CPUの構成を維持。available 3 GiB以上を暫定運用目安とする |
| 空き容量 | WSL 1,007 GiB中926 GiB空き、Windows C: 1.9 TiB中約1.4 TiB空き | 環境・データ・重みの合計30 GiBは計画見積もり。Windows・WSL各50 GiBを空き容量の下限とする |
| GPU | RTX 5070 Ti、VRAM 16,303 MiB、NVIDIA-SMI 615.78.05、KMD 617.42、CUDA UMD 13.4 | GPU認識済み。PyTorch GPU演算は未検証で、G3にて確認する |
| GitHub・エディタ | 通常WSLのGitHub CLIはkenobixで認証済み。VS Code Remote WSLはUbuntu-24.04に接続済み | 接続を再設定しない。認証情報は記録しない |

Codex実行環境ではWSL2/Ubuntuを確認した一方、GPUデバイスへのアクセスはOSに拒否され、`gh auth status` は未認証と報告された。これはCodexの隔離された実行環境の観測であり、通常WSLのGPU認識やGitHub CLI認証を否定しない。Codex環境からPyTorchのGPU演算は検証していない。再インストール、再認証、権限変更を行わない。利用者の通常WSL測定を実機の基準として採用する。

G0時のCodex環境で確認できたツールはGit 2.43.0、GitHub CLI 2.45.0、Python 3.12.3、pip 24.0、Node.js 24.22.2、npm 11.19.1、Codex CLI 0.167.0、Ollama CLI 0.40.15、Docker CLI。Python venv機能は利用可能だった。Java、TLC、Go、PyTorchはCodex実行環境で未確認または未導入と判定され、Docker daemonとOllama serverは接続確認できていない。通常WSLでの同じツール一覧は未確認で、G1で必要なツールの導入状況を利用者の通常WSLで確認する。Codex側の欠落を通常WSLに適用しない。

G0で確認した既存スキルはリポジトリ内の`.agents/skills/frontend-design`と`.agents/skills/yomiyasu`で、`.claude/skills`のリンクは同じ実体を参照する。`remotion-best-practices`は`260402/`配下の個別スキルである。Codex system/plugin skillsはCodexセッション側の提供範囲で、リポジトリのスキルとして重複登録しない。利用者はCodex拡張の正常起動を確認済み。Claude CodeはCodex実行環境でCLIを確認できず、OpenCode CLIは同環境でログ書き込み制限により起動確認できなかった。これらの結果から通常WSL端末の導入状態や認識範囲は推定しない。

G1では共通のGit・GitHub接続とVS Code Remote WSL上でのリポジトリ利用を確認する。G1に必要なツールと依存は、この工程で通常WSLの構成を確認し、正確な版と組み合わせを選んで固定する。System Verification用のJava・TLC・Go、MiniLM用のPython venvとGPU対応PyTorch配布物・CUDA関連依存も含む。後続工程で初めて必要になるツールは、その工程で版を選ぶ。GPU演算、数値比較、性能、停止・再開はG3で判定する。Docker、Node.js、Claude Code、OpenCode、ローカルLLMは両企画で任意とする。

WindowsとWSLの空きをそれぞれ確認し、新規書込みにより片方でも50 GiB未満になる見込みなら、その書込みを停止する。合計30 GiBの見積もりや容量異常への対応は[全体計画](next_project_plan.md#暫定予算と停止条件)と[R10](risk_register.md)に従う。

## G1の手順

G0の受入、計画の独立レビュー・利用者承認・main統合の後、統合後の完全SHAと利用者が承認した残りの作業枠を記録してG1を開始する。

1. S0でプロジェクトのAGENTS.md、Claudeの参照設定、既存リンク・lock・worktreeを照合する。基準mainのClaude設定にはsudo apt系の許可がある。外部スキルの試験ではこの設定を引き継がず、リポジトリの共通指示だけを参照する。
2. S1で用途が確定した場合だけ、下表の「事前」から必要なものを選ぶ。最初はSuperpowersの2スキルまで。提供元、**完全SHA**、個別ディレクトリ、ライセンス、依存、hook、外部通信・書込み先をレビューする。スキル本文に含まれるコマンドも実行前の審査対象とする。
3. S2は外部スキルを試す場合に適用する。秘密のない使い捨て環境に限定導入し、小さな既知不具合の修正、回帰、範囲外書込みの拒否、別担当による再確認までを記録する。worktreeは作業分離用。隔離は実行環境の権限・マウント・通信で強制する。失敗時は追加分だけを外して元の作業手順で再確認する。
4. S3でプロジェクト固有の実行ツールと参考スキルを選ぶ。スキルを実行エンジンの代用にしない。共通ツール確認と共通設定は一度だけ行い、Java・TLC・GoとPython venv・PyTorch・CUDAのプロジェクト固有依存は別々にする。初期上限、停止条件、承認は[全体計画](next_project_plan.md)に従う。

## G1の受入

通常開発の既定はVS Code Remote WSL、Codex標準サンドボックス、企画別Git worktreeとする。メインウィンドウは共通計画・進捗管理・Git統合に使い、各企画は別々のウィンドウと独立したCodexセッションで進める。人の監督下で、レビュー済みコードと承認済みの入力を扱う。対象外の読取りは標準サンドボックスで強制遮断されない。秘密・認証情報・個人情報にアクセスせず、入力や添付にも含めない。外部連携・送信・追加支出や `main` へのpush・mergeは事前承認を要する。無断の破壊的なGit操作を禁止し、既存のworktreeと差分を保護する。

G1の必須条件は、基準SHAと実行範囲の確認、ツール・依存の版固定と分離、クリーンcheckoutでのCPU最小fixtureの正例・負例の再現、採用する経路での許可操作の成功と対象外書込み・未承認のシェル通信の拒否。模擬ファイルで必要な境界を対照し、境界を満たさないツールは通常開発の書込み経路から外す。追加承認が必要な操作は対象と範囲を明示し、該当する変更があれば未承認時の拒否と承認範囲内での成功を照合する。対象SHA、ツール版、実行・承認の範囲、試験IDと原ログを残し、適用できる既存証跡を再利用する。GPU演算の判定はG3で行う。

`g1-restricted` の常用、専用WSL・VMの構築、MCP全拒否および全外部経路の網羅はG1の必須条件から除外する。強制的な読取り遮断などが必要なら、その作業に限って適切なプロファイルを使う。信頼できないコードの自動実行、自律エージェント、認証・実データ・外部経路の強制分離が必要な作業は、該当工程で必要な境界の検証を終えるまで開始しない。

独立担当は基準、変更箇所、適用できる証跡と残存リスクを1回照合する。必須の証跡が揃わない作業は保留する。任意スキルが不適合なら追加分を撤去して既存構成で必要な試験を行う。G1は技術判定と利用者の最終承認を分け、承認後にG2の正式保留を記録する。

| 変更の範囲 | 受入手順と証跡 |
|---|---|
| リポジトリに共有する設定・依存・スキル | 共通環境の変更だけを専用PRに置く。変更範囲に対する独立レビューと利用者承認後に統合し、統合後の完全SHAのクリーンcheckoutで影響する最小fixtureと拒否試験を確認する |
| 端末固有の変更 | 設定ファイルや認証を共有版に含めず、対象端末の版、許可、変更差分、戻し方を記録。独立担当が必要な試験範囲と証跡を確認し、利用者承認とクリーンcheckoutでの再現を記録する |
| 共通設定に差分がない | 専用PRを省き、基準SHAと既存構成での必須試験を記録する。端末変更があればその受入を追加する |

## 候補別の導入方法

表中の「単体配置」は対象の固定SHAをcheckoutした読み取り用ソースから監査した個別スキルディレクトリ全体を、空の専用環境に `cp -R "$REVIEWED_SKILL" "$PROJECT_SKILLS/$NAME"` で配置する方法。依存するscripts・通知・ライセンスを含め、個別配置を提供元が想定しない場合は資料参照に留める。復旧は追加前のスナップショットに戻して一覧と既知fixtureを再照合する。プラグインのディレクトリをスキルとしてコピーしない。

G1の必須ツールの版はG1で選ぶ。後続工程で初めて必要になるツールの版は、その工程で選ぶ。ツールを導入する前に、対象工程で正確なリリース版、提供元、実行環境との互換性、ライセンス、依存、必要な権限を確認し、必要な利用者承認を得る。リリース成果物とソースSHAの対応を確認して記録する。チェックサムを照合し、照合した値を依存の固定に使うlock・hashとともに記録する。確認の根拠や必要な承認が不足している場合や、任意ツールの用途がない場合は導入しない。

CLIの新規導入・版変更に先立ち、対象の正確なリリース版について利用者の明示的な承認を得る。承認されていない版の導入や、その版への変更は行わない。複数のツールについて、それぞれの正確なリリース版、導入理由、必要な権限を一覧にし、一括で承認を得てもよい。

導入前の確認を終えたうえで、CLIの `$VER` には利用者が承認した正確なリリース版だけを指定する。npmは専用ディレクトリで `npm install --save-exact PACKAGE@"$VER"`、Pythonは専用venvで `python -m pip install PACKAGE=="$VER"`。再現時は記録した版と依存を使う。承認済みの版と条件で再現する場合は、別途承認が必要な操作がなければ、同じ版の承認を再度得る必要はない。撤去は専用環境を廃棄する。MCPは接続登録・認証も解除する。普通のCLIは3クライアントいずれも許可されたshellから利用する設計であり、ネイティブ統合は前提にしない。外部スキルの移植性はクライアント別の起動試験まで未確認。表の「未」は基準リポジトリに当該追加物がない意味で、利用端末全体の判定ではない。

| 提供元・調査版／個別名 | 種別・時期・状態 | 用途、導入・権限、確認と代替 | 許諾の手掛かり |
|---|---|---|---|
| [obra/superpowers](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7) · systematic-debugging、verification-before-completion | スキル・事前・未 | 全工程。単体配置、原因を特定できるfixtureと完了証拠を試す。全プラグインとの二重登録を避け、既存手順で代替 | MIT |
| [trailofbits/skills](https://github.com/trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4) · property-based-testing、differential-review | スキル・必要時・未 | V/O/Guard。単体配置。生成入力と差分読取りを限定し、既知の違反例を検出。通常の回帰で代替 | CC-BY-SA-4.0 |
| [Orchestra-Research/AI-Research-SKILLs](https://github.com/Orchestra-Research/AI-Research-SKILLs/tree/773a52944ba4747a18bd4ae9ade53fff041adcbc) · nanogpt | スキル・着手時・未 | L0でhuggingface-tokenizers、L1でnanogptを候補とする。単体配置。学習スクリプト・データ取得は別審査。小構成を説明できるか確認。nanoGPT原典で代替 | MIT |
| [huggingface/skills](https://github.com/huggingface/skills/tree/aafb3adfb80951cc90836cc6fd17bb345aa49eef) · huggingface-datasets、hf-mem、huggingface-trackio | スキル・必要時・未 | L0/L4。単体配置。Hub送信・認証は既定無効。ローカルfixtureのsplitを確認。manifestと実測ログで代替 | Apache-2.0 |
| [NVIDIA/skills](https://github.com/NVIDIA/skills/tree/de63a5c968f10bf5c03870bb3cceda7959c3fc19) · compute-sanitizer-diagnose-cuda-bugs | スキル・必要時・未 | G7。単体配置。プロファイラ権限とWSL機能を確認し、模擬演算を診断する。公式ツールの手動利用で代替 | Apache-2.0とCC-BY-4.0の許諾ファイルあり。個別適用は導入前確認 |
| [huggingface/kernels](https://github.com/huggingface/kernels/tree/21c45aec5e48b25a0ee4ea00199f262676a36317) · triton-kernels、cuda-kernels | スキル・必要時・未 | G7。kernel-builder配下から単体配置。配布物の動的ロード・ビルドは別審査。参照演算との一致を確認。PyTorchで代替 | Apache-2.0 |
| [tlaplus/AgentSkills](https://github.com/tlaplus/AgentSkills/tree/f2adb5e4e2c6250661d1aff8bcc0b9f92d5442ec) · tlaplus-from-source、tlaplus-add-variable | スキル・着手時・未 | V0。単体配置。固定DBソースの読取りに限定し、生成モデルを対応表と照合。TLCと手動仕様化で代替 | MIT |
| [upstash/context7](https://github.com/upstash/context7/tree/dd443f807fb8d4d54ed05ffde176b21c159530ae) · Context7（MCP）、ctx7（設定CLI） | MCP・必要時・未 | 資料参照。専用環境でnpmのctx7を固定。OAuth・APIキー生成と設定書込みの承認後に `ctx7 setup` でMCPを選ぶ。無認証の試験ではsetupを省く。公開資料だけで照会試験し、撤去時は `ctx7 remove` と登録・資格情報の残存確認を行う。公式資料の直接参照で代替 | MIT |
| [vercel-labs/skills](https://github.com/vercel-labs/skills/tree/e7fd0e9e52f029fe87729d8185cb8caf7049f678) · skills | 管理CLI・必要時・未 | 共通。npmのskillsを固定し skills list。複数クライアントが同じ実体を参照するため重複・lock変更を確認。単体配置で代替 | MIT |
| [openai/skills](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431) · openai-docs | Codexスキル・見送り・セッションに既存 | 共通。システム同梱分の重複配置を避ける。必要時はローカル版を確認し、公式資料参照で代替。Claude/OpenCodeへの移植は未確認 | 個別許諾を導入前確認 |
| [anthropics/claude-plugins-official](https://github.com/anthropics/claude-plugins-official/tree/0fbfda5a91f4adc311daca25acc99132f40f0b6e) · pr-review-toolkit の code-reviewer | Claudeプラグイン・必要時・未 | 独立レビュー。固定checkoutで claude --plugin-dir "$PLUGIN_DIR"、使い捨てセッションに限定。hook/許可ツールを検査し既知差分を読む。起動指定を外して撤去。別セッションで代替 | 収録元はApache-2.0、個別のLICENSEを導入前確認 |
| [wshobson/agents](https://github.com/wshobson/agents/tree/c96b5f6552dba32e4492307493ee613581430715) · code-documentation-code-reviewer | Claudeサブエージェント・見送り・未 | 文書レビュー。上と同じ限定起動。ツール委譲と他のreviewerとの重複を確認。読み取り専用役で代替 | MIT |
| [harbor-framework/harbor](https://github.com/harbor-framework/harbor/tree/cf4bd0043f4e3a91847edf1b799343caf74cf182) · harbor | 実行CLI・必要時・未 | G2拡張。venvにharborを固定。VM・コンテナ・APIへの権限は環境ごとに制限。秘密なしfixtureで採点器分離を試験。手動台本で代替 | Apache-2.0 |
| [promptfoo/promptfoo](https://github.com/promptfoo/promptfoo/tree/42ee857e75b63b8423b58beaa24ba0bc9f07602c) · promptfoo | 評価CLI・必要時・未 | 応答の比較。npmのpromptfooを固定。ローカルfixtureで期待値を照合し外部provider呼出・テレメトリを審査。pytestで代替 | MIT |
| [microsoft/playwright-cli](https://github.com/microsoft/playwright-cli/tree/dc5f4d5616ab5a28ded12fd7101a4d49bd59a820) · playwright-cli | ブラウザCLI・必要時・未 | 将来のUI。npmの@playwright/cliを固定。専用ブラウザプロファイルでローカル画面だけ確認。認証情報の流用を避ける。手動デモで代替 | Apache-2.0 |
| [tlaplus/tlaplus](https://github.com/tlaplus/tlaplus/tree/40a7882d69f4d99c29b431d53345417a17812625) · TLC、SANY | 検査器・G1・未 | G1で公式リリースのtla2tools.jarを選び、導入前の確認・承認手順に従ってJavaのクラスパスに限定配置する。形式検証で正常・変異を検査する。撤去はJARの参照解除。未導入時は仕様レビューまで | MIT |
| [Z3Prover/z3](https://github.com/Z3Prover/z3/tree/e607aa75782e0b281415073ea676a1bfd58720d1) · Z3、z3-solver | SMT・見送り・未 | V拡張。venvにz3-solverを固定。小さな矛盾式がunsatになることを確認。資源上限を付け、有限モデルはTLCで代替 | MIT（LICENSE.txt） |
| [google/or-tools](https://github.com/google/or-tools/tree/bf6d356392ad4230ae55230a2256407aa0de84a8) · OR-Tools、CP-SAT | ソルバー・着手時・未 | O3。venvにortoolsを固定。ネイティブwheelと依存を検査。極小最適値で総当たりと照合。未導入時はO1まで | Apache-2.0 |
| [anthropics/skills](https://github.com/anthropics/skills/tree/e4bb5d960d87126ff3b3a8af1a104b7db67560ba) · frontend-design | 既存スキル・必要時・ルート同梱 | 将来のUI。再配置不要。既存リンクとライセンスを確認し、静的デモで利用。既存ページの様式で代替 | 対象スキル Apache-2.0 |
| [remotion-dev/skills](https://github.com/remotion-dev/skills/tree/a3f4098a2afd0e13f6a6f8c8760e275f75457ea9) · remotion-best-practices | 既存スキル・必要時・260402のみ | デモ動画。既存の個別配置を参照。Node・描画・フォント等を確認し秘密なし短尺で試験。テキストデモで代替 | 個別許諾未確認 |
| [nanaism/yomiyasu](https://github.com/nanaism/yomiyasu/tree/db78b9bc5e868549b517a037df7a4d1c93edac23) · yomiyasu | 既存スキル・事前・基準mainに同梱 | 文書推敲。Python標準ライブラリでlint。既存ClaudeリンクとCodex配置を利用。OpenCodeは未確認。対象外の文書を渡さず、原典との目視照合を併用 | MIT＋Unicode通知 |

追加候補は、既存セッションで担当を分けても不足がある場合に検討する。まず特定のレビュー役を別途導入せず、既存セッションに「設計」「実装」「読み取り専用の独立レビュー」の責任を割り当てる。役割名と配布されるagent IDを区別する。MLは研究・GPU計測、形式検証はモデルと実装対応、最適化は制約と検査器、Guardは権限と障害復旧を別の観点から読む。TLA+以外の形式検証補助（[michael-denyer](https://github.com/michael-denyer/agent-formal-verify)、[petekp](https://github.com/petekp/agent-skills)）、cuOpt、量子化、追加学習、外部実験トラッカーは、既存手順で解決できない具体的な問題が生じたときだけ再検討する。

## クライアントへの対応

公開配布物で確認した経路を示す。個別スキルの発見、依存、実行権限は固定クライアント版で試す。「単体候補」は共通のSKILL.mdを各クライアントで読む候補、「未確認」は専用配布やその版の動作を確認できていない意味。

| 候補 | Codex | Claude Code | OpenCode |
|---|---|---|---|
| Superpowers | 固定ツリーにプラグイン | 公式marketplaceあり | 固定ツリーに導入手順あり |
| Trail of Bits／Orchestra | 単体候補 | 固定ツリーにmarketplace | 単体候補 |
| Hugging Face Skills／NVIDIA Skills | 単体候補。NVIDIAは一部にプラグイン定義あり | 固定ツリーにmarketplace | 単体候補 |
| HF Kernels／TLA+ AgentSkills／Remotion | 単体候補 | 単体候補 | 単体候補 |
| Context7 | MCP手動登録候補 | 上流が設定対象に記載 | 上流が設定対象に記載 |
| Vercel Skills CLI | 上流が対応を明記 | 同左 | 同左 |
| OpenAI Skills | Codex用、既存分を利用 | 未確認 | 未確認 |
| Claude公式／wshobson | Claude用設定の互換は未確認。wshobsonの一部にCodex定義あり | 個別プラグイン・エージェント | 未確認 |
| Harbor／TLC／Z3／OR-Tools | 許可されたshellから実行 | 同左 | 同左 |
| Promptfoo／Playwright CLI | shellから実行。Promptfooは別にCodex配布あり | shellから実行。Promptfooは別にClaude配布あり | shellから実行 |
| frontend-design／yomiyasu | 固定mainの .agents/skills | 固定mainの参照リンク | 単体候補、起動確認なし |

単体配置先はCodexで .agents/skills、Claude Codeで .claude/skills、OpenCodeでは対象版の探索規則を基準にする。現行のClaudeリンクを保ち、同一スキルの複製と二重登録を避ける。[Codex](https://learn.chatgpt.com/docs/build-skills)・[Claude Code](https://code.claude.com/docs/en/skills)・[OpenCode](https://opencode.ai/docs/skills/)

Superpowersの追加候補は test-driven-development、requesting-code-review、receiving-code-review。専門候補はHugging Faceの追跡・メモリ推定、Orchestraの評価・推論、NVIDIAのプロファイリングから必要なものを選ぶ。個別名の確認が済んだものだけを導入対象にする。依存や機能が重なる場合は既存ログ、PyTorchの参照処理、公式資料を先に使う。既存案件でのスキル導入を横展開する際は、ロックに載らない手動配置やCLI外の許可も記録する。

## G3のGPU予備実験

G1受入とG2の正式保留記録を確認してから、共通のG3を開始する。作業枠は4時間以内、GPU予備実験は再試験を含めて合計60分以内とし、GPUジョブは同時に最大1件とする。

G0では通常WSLの `nvidia-smi` でRTX 5070 Ti 16GBを認識した。G3では固定環境のPyTorch GPU演算を含む必須5項目に合格し、利用者が正式受入を承認した。適用範囲は合成fixtureに限る。 [G3正式受入](work_log.md#g3の正式受入2026-12-03)

Windows側ドライバを使うWSL2にLinux表示ドライバを重ねて導入しない。PyTorch 2.7の公式発表はBlackwell向けCUDA 12.8 wheelの提供実績を示す。実行時は対象Python・OS・ドライバでサポートされる公式wheelを固定し、認識、演算、数値・性能を別々に記録する。[NVIDIA WSLガイド](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)・[PyTorch公式リリース](https://pytorch.org/blog/pytorch-2-7/)

| 段階 | 予定する試験 | 次へ進める証跡 |
|---|---|---|
| G3.1 | Windows側で `wsl --version`、WSL側で `nvidia-smi`、空き容量、Pythonとtorchの版、torch.version.cuda、デバイス名・compute capability・利用可能archを記録 | 認識と対応版を確認。ドライバ更新が必要なら変更前に停止 |
| G3.2 | 合成IDのみの小モデルでFP32のforward/backward・更新、対応時はBF16と比較。`pytest -q tests/test_gpu_smoke.py` を予備実験用ディレクトリに用意 | 下記のFP32照合と、採用するdtypeの照合に合格。失敗時は原因と結果を残し、構成変更後に再検証 |
| G3.3 | 同じ設定で5〜15分測定し、GPU同期、VRAM、tokens/s、保存時間、温度・電力の観測可否を記録 | 収まる系列長・batch・実効batchと上限を得る。不足時は縮小 |
| G3.4 | 短時間上限で協調停止、強制終了時の前版保持、checkpointの復元を試す | 連続runと再開後のサンプル位置・状態を照合。長時間runは合格まで保留 |
| G3.5 | 実測からトークン予算と評価・保存を含む所要時間を算出 | 実機・データ・版・予算・未測定項目と判断を記録。全段階の結果を照合し、独立確認と利用者の判断を記録する。共通準備の統合後にV0・L0の開始を判断する |

### 数値の受入

初期重み、入力ID・教師・mask、演算構成、optimizerと初期状態、seedを同じfixtureから供給する。dropoutは無効にする。まずCPU FP32を参照としてGPU FP32と比較する。演算精度の設定と使用APIを記録し、FP32比較ではTF32など精度を落とす設定を無効化する。BF16を採用する場合は混合精度のGPU経路を同一GPUのFP32経路と比較し、損失の集計とoptimizer状態のdtypeを固定する。BF16が不合格でFP32を採用する場合は、変更後の設定で時間・VRAM・再開も再確認する。

logits、loss、各パラメータの勾配、optimizerの1 step後の重みと更新差分を確認する。shape、対象名、有限値、勾配欠損の有無を照合し、固定fixtureでは少なくとも選定した重みが実際に更新されることを要求する。各テンソルは `abs(actual - reference) <= atol + rtol * abs(reference)` で照合し、最大絶対誤差と不一致件数を保存する。FP32小fixtureの暫定値はv3.0およびL1の比較案に合わせた `atol=1e-5, rtol=1e-4`。これは保証値ではない。BF16の暫定値はPyTorch 2.15文書の `torch.testing.assert_close` のBF16既定値に基づく `atol=1e-5, rtol=1.6e-2`。混合精度の経路全体を保証する値ではない。比較値をFP32に変換しても、確定した許容差を明示的に渡す。誤差が重みの比較に隠れないよう更新差分を別に照合する。

確定する許容差は対象別に記録し、参照演算の縮約順、値のスケール、dtypeの丸め、意図した誤りを検出できる負例を根拠に、合否用runの前に固定する。閾値を満たさない場合は不合格とし、結果だけを理由に緩めない。方式変更が必要なら別の試験計画として根拠・承認・新旧結果を残し、G3合格までL2へ進まない。[PyTorchの数値精度](https://docs.pytorch.org/docs/2.15/notes/numerical_accuracy.html)・[許容差の定義](https://docs.pytorch.org/docs/2.15/testing.html)

途中で中断した場合も未実施の試験を明記し、未達の必須条件があれば不合格を記録する。不合格後はV0とMiniLM L0・L1のCPU範囲を実施できる。L0にはデータ利用範囲の確定も必要となる。L1の正式受入には、G3合格後のGPU照合を含める。

G3のコードは将来の予備実験用fixtureとする。L2の開始前には、採用構成でG3.2〜G3.4の数値照合、短い予備run、停止・再開対照を再確認する。採用するモデル・データ・保存形式を変更した場合は、変更後の構成で影響する試験をやり直す。L2のほかの開始条件は[MiniLM計画](plan_minilm_lab.md#工程と合格条件)を参照する。
