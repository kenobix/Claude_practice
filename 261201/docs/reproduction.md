# 再現手順

固定DBは `e8c730ea392ac77bbe9e88d649c6a90d1e7ef8aa`。Linux/WSL2のext4上で、G1のEclipse Temurin JDK 21.0.13.1+2、TLA+ Tools配布タグ `v1.8.0`、Go 1.27.4（`GOTOOLCHAIN=local`）を使う。JARのSHA-256は [環境ログ](../evidence/v0/environment.log) に記録した。

コマンドはリポジトリのルートから実行する。新しい実行を始めるたびに専用一時領域を作る。試験用checkoutのHEADとインデックスをその領域に置き、元のリポジトリからはGitオブジェクトを読み取る。

```bash
export LAB_TMP
LAB_TMP=$(mktemp -d /tmp/system-verification-261201.XXXXXXXX)
lab_dir="$PWD/261201"
source "$lab_dir/scripts/lab-env.sh"
```

## V0 固定DBの基準回帰

```bash
checkout=$(bash "$lab_dir/scripts/checkout-db.sh" db-baseline)
(cd "$checkout" && go test ./internal/engine ./internal/recovery)
```

両パッケージが終了コード0で成功することを確認する。元のV0のJSONイベントは [evidence/v0/ids](../evidence/v0/ids/) に保存した。`gzip -dc` で `v0-baseline.jsonl` に展開すると、同梱のマニフェストで原ログのSHA-256を照合できる。

## V1 構文・意味の検査と期待例

```bash
mkdir "$LAB_TMP/sany"
cp "$lab_dir/spec/Durability.tla" "$LAB_TMP/sany/"
(cd "$LAB_TMP/sany" &&
  java -XX:-UsePerfData -Djava.io.tmpdir="$TMPDIR" -cp "$TLA_JAR" tla2sany.SANY Durability.tla)
bash "$lab_dir/scripts/run-tlc.sh" Examples Examples
```

SANYが成功し、TLCが9件の初期状態から期待例の終点に到達することを確認する。各例の期待値は [Examples.tla](../spec/Examples.tla) にある。

## V2 通常探索と到達性

```bash
bash "$lab_dir/scripts/run-tlc.sh" Durability Small
status=0
bash "$lab_dir/scripts/run-tlc.sh" Durability Reachability || status=$?
test "$status" -eq 12
rg -Fx 'Error: Invariant NoAckRecovery is violated.' "$LAB_TMP/tlc-Reachability/stdout.log"
```

通常探索では残キュー0、予期しないdeadlockと不変条件違反0件を確認する。到達性検査は `NoAckRecovery` の違反が期待結果。反例で正常な成功応答、停止、再起動の順に進み、応答済み通番が復旧したことを確認する。結果は `$LAB_TMP/tlc-Small/` と `$LAB_TMP/tlc-Reachability/` に出る。

## V3 早期応答の変異

```bash
status=0
bash "$lab_dir/scripts/run-tlc.sh" Mutant Mutant || status=$?
test "$status" -eq 12
python3 "$lab_dir/scripts/counterexample.py" "$LAB_TMP/tlc-Mutant" > "$LAB_TMP/early-ack.reproduced.json"
```

期待結果は `AckPrefix` の違反。停止前に通番1を応答し、再起動で通番1が欠けることを確認する。再探索では同じ性質を破る別の要求が選ばれる場合がある。V4の入力には保存済み反例から作成した [early-ack.json](../fixtures/early-ack.json) を使う。

## V4 固定DBでの反例の再現

```bash
bash "$lab_dir/scripts/run-go-regression.sh" normal
bash "$lab_dir/scripts/run-go-regression.sh" mutant
```

2コマンドとも、各版が期待した結果を返したときに終了コード0となる。内部ではそれぞれの専用checkoutに試験とfixtureを置き、`go test -json ./internal/engine -run '^TestAckRecovery$' -count=1` を実行する。変異版では子の試験コードにearly ACKを追加し、正常版と同じ `before_write` の位置で停止を通知する。親は通知を受けてSIGKILLし、子がそのシグナルで終了したことを確認してからDBを開き直す。

| 版 | 親の応答列 | 復旧通番と値 | `TestAckRecovery` の結果 |
| --- | --- | --- | --- |
| 正常版 | 空 | 通番0、キーなし | `run` 1件、`pass` 1件、終了コード0 |
| 変異版 | 通番1 | 通番0、キーなし | `run` 1件、`fail` 1件、終了コード1、`ACK_PREFIX_MISSING` |

正常版は `go test ./internal/engine ./internal/recovery` でも成功する。変異版の基準回帰では、期待どおり失敗することを別に確認した `TestAckRecovery` を `-skip '^TestAckRecovery$'` で除外する。対象テストのJSONL、stderr、終了コード、入力のハッシュ、子の差分、判定は `$LAB_TMP/v4-normal/` と `$LAB_TMP/v4-mutant/` に出る。

TLCは各実行でヒープ4 GiB、2 workers、10分以内。結果を保存したら、専用一時領域のcheckout、キャッシュ、TLCの状態ファイル、生成DBを片付ける。受入証跡は [受入記録](acceptance.md) から参照できる。
