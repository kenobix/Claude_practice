# MiniLM Lab 開発計画

本企画はブランチ `feat/minilm-lab`、worktree `~/projects/Claude_practice-261202` で進め、書き込み範囲を `261202/` に限る。形式検証とはworktreeと固有依存を分け、共通ファイルは同時に変更しない。Python venv・PyTorch・CUDAは本企画の専用環境に置く。通常開発は[共通の運用手順](g1_environment_runbook.md#実運用と後続工程)に従う。未審査コードの自動実行や認証・実データの強制分離が必要な場合は、その作業の前に必要な隔離を検証する。データ許諾と評価集合の分離は各工程で確認する。

小規模なdecoder-only言語モデルを初期重みから学習し、計算予算内で評価・推論まで再現する。既存の予測モデル配信、RAG、ローカルLLMの利用から、語彙・因果マスク・損失・生成時のメモリを作る段階へ進む。企画名は既存の蒸留モデルの再現を指さない。構成の参考は[nanoGPT](https://github.com/karpathy/nanoGPT)、小規模モデルの学習実験は[TinyStories](https://arxiv.org/abs/2305.07759)。論文の結果を本機の目標値に流用しない。

## データの流れと境界

許諾を確認した文書 → data/manifest.jsonl → 重複グループ単位のtrain/validation/test → trainだけから得た語彙 → token列 → PyTorchモデル → checkpoint → 評価・推論。manifestには文書ID、取得版、利用条件、正規化方式、内容hash、重複group、splitを持たせる。正規化hashと近似候補の照合を分け、閾値・未検出の可能性を記録する。評価文書と派生テキストへの学習側からのアクセスを分離する。権利未確認の原文・重みは配布を保留し、自作fixtureで経路だけ試す。

src/minilm/ に下表のモジュール、configs/ にseed、語彙、層数、幅、head数、系列長、dtype、実効batch、学習率、token予算を置く予定。runごとに構成とコード・データのhash、機器情報、JSONLのstep/累計有効tokens/loss/経過秒、停止理由を保存する。入力は整数IDと有効位置、出力は位置ごとの語彙logits。教師は1位置先のID、paddingは分母から除く。MVPは単一GPU、単一モデル系列、ローカルCLI。分散学習、公開API、既存重みの微調整、独自CUDA/Tritonは後続候補。

## 工程と合格条件

| 工程・開始条件 | 予定ファイルと実行手順 | 期待結果・保存する証跡 |
|---|---|---|
| L0・G1受入、G2の正式保留記録、G3の合否記録、共通準備の統合SHAと利用者の開始承認、データ利用範囲の確定 | data.pyで重複処理・分割、tokenizer.pyでUTF-8 byte-level BPEを作る。形式検証V4には依存しない。既存Tokenizersと同じ前処理・特殊ID・merge表で比較。`pytest -q tests/test_data.py tests/test_tokenizer.py` | split間同一groupが0件。未知Unicode・空文字・予約文字列、往復、保存後のID一致。同点mergeは規則を固定。別学習の語彙は圧縮率と時間を比較 |
| L1・L0合格 | model.pyで埋込み、位置、masked self-attention、MLP、残差、正規化、語彙射影を接続。`pytest -q tests/test_model.py` | 未来のIDを変えて過去logitsが不変。参照attentionとのFP32照合は暫定 atol=1e-5、rtol=1e-4。固定32系列以内で平均train lossが初期値の50%以下。パラメータ数は重複なしの実要素数を記録。G3合格後のGPU照合を終えてからL1の正式受入を判定 |
| L2・G3全体の合格、L1合格、採用構成でのG3.2〜G3.4再確認、個別学習枠の承認 | train.pyで混合精度、勾配蓄積、評価、協調停止を追加。`pytest -q tests/test_resume.py` の後 `python -m minilm.train --config configs/pilot.json`。pilot実測で再見積もり | CPU決定的fixtureで連続N stepと途中再開のstep・サンプル順・重みが一致。GPU誤差は対照runで事前登録。NaN・時間切れ・容量不足時の保存版と停止理由を確認。初回は100万学習tokenまたは2時間の早い方で停止。追加学習はpilot結果と予算を再承認してから実施 |
| L3・有効なcheckpoint | evaluate.pyで固定validationを使って候補を選ぶ。初期重みとtrain由来unigramも比較し、設定と最終候補を凍結して `python -m minilm.evaluate --run runs/accepted --split test` | 負の対数尤度の総和÷有効予測token数の自然指数がPPL。空分母はエラー。同一Tokenizer・同一testで学習後の平均lossが初期重みより低ければ合格。改善なしは試験結果として報告し、学習成果の受入は保留。ベースラインとの差、件数、予算、固定生成例を保存 |
| L4・L3凍結 | generate.pyでgreedy、終了条件、KV Cache、混在長batchの順。`pytest -q tests/test_generate.py` と `python -m minilm.generate --config configs/bench.json` | 同じ重み・入力・dtypeで各位置のlogitsが登録誤差内。greedy固定例と単独/batch生成が一致。同点付近の差は許容差内か別途調査。EOS、空入力、入力＋生成がcontext上限以下・超過の場合、容量超過を試験 |

G3が不合格でもL0とL1のCPU試験は進められる。CPU試験を終えた時点ではL1の一部完了と記録し、G3の再検証合格後にGPU照合を行う。L2は表の開始条件がすべてそろってから開始する。企画の正式保留・再開は[全体計画の手順](next_project_plan.md#開発順序と開始判断)に従う。

## 比較の目的と最終testの扱い

初期重みとの比較で同じモデルが学習により改善したかを判定する。trainから得た平滑化unigramは、文脈を使わない基準である。平滑化方式・予測対象ID・分母をvalidationまでに固定し、最終testでは学習済みモデルと同じ語彙と評価位置で参考値を報告する。初期重みからの改善と再現可能な測定をMVPに求める。unigramを上回る条件は設けない。この段階の小さなモデル・短い学習枠では、基準との差の測定自体が次の実験を決める証拠になる。

validationだけで学習率・モデル規模などを調整する。最終testの実行前に、対象候補・初期版・unigram・語彙・評価コード・原文集合のhash、指標と合格条件を固定する。隔離したtestで最終評価を一度行い、同じ固定条件の再現確認は変更や選定に用いない。test本文や結果を調整に使用した場合、または分割間の混入を発見した場合は該当testの判定を無効とする。新たに非重複・未使用のtest集合を確保し、汚染範囲に応じて分割・語彙・学習をやり直す。変更案はvalidationで選び直し、固定条件を再承認してから新しいtestで一度評価する。確保できない場合は受入を保留する。

Tokenizerが異なる場合、token単位のPPLは各モデルの記述値として扱う。比較には同一の正規化済み原文と文書境界を使い、テキストを覆う予測対象をそろえ、特殊トークンの扱いとUTF-8のバイト分母を固定したbits/byteを使う。

## 測定・復旧・受入

G3の実測は合成IDを使った埋込みと語彙射影に限る。attentionを含む採用構成の性能と停止・再開はL2開始前に確認する。 [G3正式受入](work_log.md#g3の正式受入2026-12-03) L1の初期構成案は語彙4096、6層、幅256、4 heads、FFN 1024、context 256、埋込みと出力の重み共有。G3の結果に応じて縮小する。語彙サイズを含め実パラメータ数を算出する。5〜15分のpilotで有効tokens/s、peak allocated/reservedと機器全体の使用量を別記する。本学習の予測時間は予定tokens÷定常tokens/sに評価・保存時間を加える。データ、語彙、seed、トークン予算、実効batchを固定し一変数だけ変える。語彙の異なるモデル間は同じ原文上で、総負対数尤度を ln(2) とUTF-8バイト数で割ったbits/byteを比較する。BOS、EOS、文書境界の扱いを固定する。

checkpointはモデル、optimizer、scheduler、使用時のscaler、CPU/GPU乱数、sampler位置、データ・語彙hashを更新境界で一時保存し、検証後に原子的に切り替える。前版を保持する。書込み中断・不一致・非有限勾配を注入し、最後の正常版から再開する。信頼できる自作checkpointだけを読み、外部の任意コード・pickleを実行しない。

推論はウォームアップ後にGPUを同期し、入力長・生成長・batch・試行数をそろえ、prompt長32/128/256、生成32/64、batch 1/2/4のうちcontextとVRAM内の条件を選ぶ。各条件はウォームアップ3回、測定10回を初期案とする。TTFT（最初のtokenまで）、TPOT（2 token目以降の平均間隔）、tokens/s、VRAMと全試行値を保存し、少数のp95は参考値とする。誤差超過時は参照版に戻す。150〜300作業時間の計画見積もり、機器利用は[全体予算](next_project_plan.md)に従う。G3不合格時はL0・L1のCPU範囲まで実施できるが、L2のGPU学習は行わない。短縮はモデル幅・実験条件数から行う。デモは短い学習の中断と再開、損失表、同一入力のcache比較。ML担当が実装し、別のGPU・MLレビュアーが固定SHAと原ログから分母、リーク、誤差、再開を追試する。カーネル開発はG7で律速箇所が一演算に特定できた場合に判断する。[R13–R23](risk_register.md)
