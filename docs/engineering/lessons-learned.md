# 失敗事例

文書の差分を読むときや、CI通過後に仕様を確認するとき、修正後に再レビューするときに使います。PCAP AnalyzerとCI Runnerの文書では、日本語検査と製品CIが成功したあとに説明から条件が抜けていると分かりました。 [日本語技術文書の書き方](japanese-writing.md#標準手順)

## PCAP Analyzerの適用条件の欠落

PR #7では完全に捕捉したUDPペイロードを調べるという文にまとめた結果、適用条件であるフレーム全体の捕捉と時刻の正常性が抜けました。実装は、送信元か宛先のポートが53である非フラグメントIPv4 UDPを候補にし、ヘッダー・記録長・時刻が正常で、フレーム全体を捕捉できた場合にDNS構造を検査します。UDPのペイロードが完全でもフレーム捕捉不足や時刻不正であれば検査対象外です。

修正では候補の条件と検査する条件を分けて記載しました。処理の前提が複数ある場合は、条件を一つずつ並べ、候補に入っても実行されない例を確認します。この条件は当時のclassic pcap解析器のDNS構造検査に適用されます。 [仕様](../../261119/pcap_analyzer/docs/spec.md)・[実装](../../261119/pcap_analyzer/src/pcap_analyzer/packet.py)・[PR #7](https://github.com/kenobix/Claude_practice/pull/7)・[修正コミット f75d341](https://github.com/kenobix/Claude_practice/commit/f75d341234aa5635670553e3b80db677096d563b)

## CI Runnerの処理条件の過度な一般化

PR #8では、Workerが待機中のrunを取得する説明で、初回だけに当てはまるattempt作成をすべての取得に広げました。実装では初回取得のattempt番号は1です。再試行では前回のattempt番号に1を足し、新しいattemptを作ります。どちらの場合も実行権のtokenとleaseを発行します。

修正では初回と再試行それぞれの動作を記載し、共通する動作を別の文にしました。複数の処理段階がある場合は、状態ごとの分岐を先に書き出し、共通条件を特定してから文章をまとめます。ここでの番号の付け方はCI Runnerの契約です。 [設計](../../261117/ci_runner/docs/design.md)・[実装](../../261117/ci_runner/src/ci_runner/worker.py)・[PR #8](https://github.com/kenobix/Claude_practice/pull/8)・[修正コミット 08bc237](https://github.com/kenobix/Claude_practice/commit/08bc237b1eda05f72aa24cc2b67f7a6e1f87f144)

追加修正後は両PRのCIが成功し、mainへの通常マージとPagesの公開を確認しました。公開側でも両READMEの修正文を照合しました。 [PR #7のCI](https://github.com/kenobix/Claude_practice/actions/runs/45518213026)・[PR #8のCI](https://github.com/kenobix/Claude_practice/actions/runs/45518261040)・[最終Pagesデプロイ](https://github.com/kenobix/Claude_practice/actions/runs/45518548052)

## 共同編集アプリの修正後に残った下書き復元の不具合

独立レビュー時点のCIは成功していましたが、CRLFを含む更新を受理すると編集位置がずれ、切断通知がない場合は接続中の表示が残りました。この修正で旧版データを隔離して書き出せるようにしたあと、再レビューで差分が正式本文に依存する場合に書き出しが空になると分かりました。修正の再確認では、元の改行と切断の再現条件に加え、正式本文がCRLFかLFか、端末に状態と差分のどちらが残るか、すでに隔離したか、権限が失効したかを確認しました。 [PR #11](https://github.com/kenobix/Claude_practice/pull/11)・[レビュー時点のCI](https://github.com/kenobix/Claude_practice/actions/runs/45780928870)・[改行と切断の修正](https://github.com/kenobix/Claude_practice/commit/4fcd9e76f47385a72f07fa3ffe329af91b7c895d)・[復元の修正](https://github.com/kenobix/Claude_practice/commit/a2c41fbc95b2da55237ef966b0646e7e00b0ee43)

文書と付与版の分離を確認するCIは、書き出し待ちで時間切れになりました。試験コードが文書の作成後に古い接続表示で先に進む可能性があり、下書きの隔離完了も待っていませんでした。修正後は対象文書の見出し、既存文書とは異なるID、本文と順番号、隔離状態、保存された依存先の状態を確かめてから書き出します。非同期UI試験の待機条件には、処理対象のIDと処理が完了したことを示す状態を含めます。変更したのは試験コードで、最終独立再レビューでも下書き復元の不具合が2つの再現条件で解消したことを確認しました。 [失敗したCI](https://github.com/kenobix/Claude_practice/actions/runs/46034983069)・[試験コードの修正](https://github.com/kenobix/Claude_practice/commit/ea3248afee7d2a19701ded32963f63a23d860b04)・[最終独立再レビュー](../../261125/docs/acceptance.md#最終独立再レビュー)

## 自作VMで見落とした停止命令の条件

固定例、差分比較、CIが成功した時点でも、非空のバイト範囲を持つ単独の `HALT` は検査を通りました。正常なコンパイル結果だけでは見つからないため、独立レビューでは不正な命令を組み立てて再現しました。修正後は元の入力をVM実行と逆アセンブルの両方で拒否し、正しいEOFの空範囲と命令数の上限前後も再確認しました。命令列検査とコンパイラのどちらが条件を保証するかを仕様に明記しました。 [PR #10](https://github.com/kenobix/Claude_practice/pull/10)・[修正前のCI](https://github.com/kenobix/Claude_practice/actions/runs/45753002851)・[修正コミット](https://github.com/kenobix/Claude_practice/commit/cc04b91062208555e8c5967d941760a8f1f2ab70)・[修正後のCI](https://github.com/kenobix/Claude_practice/actions/runs/45799915237)・[受入記録](../../261126/docs/acceptance.md#独立レビュー指摘への対応)

## 容量待ちの間に未保存の候補が変わった

ファイル同期ソフトでは反映予定を確定した直後に端末を停止し、利用者が編集した本文の保存を容量不足で保留しました。同期を終えてから再編集し、空きを戻して同期すると、未保存の旧候補のSHA-256を現在の本文に要求したため、照合に失敗して無関係なパスも止まりました。通常反映と受理済み手動解決の両方で再現しました。 [修正前後の観測](../../261128/file-sync/docs/acceptance.md#容量待ち中に再編集した場合の回帰結果)

修正後は旧候補のサイズとSHA-256、取得できない理由を未保存の記録として残し、現在の本文を別候補として保持します。ファイルがない予約は解放し、部分ファイルと予約は引き継ぎます。対象パスを保留して別パスの同期を続け、受理済み手動解決は元の受理と操作IDを保持してローカルから再開します。次に同じ種類の処理を調べるときは、容量不足、実行間の再編集、容量回復の順で両経路を試し、本文、基準版、受理・予約・反映予定に重複がないか照合します。この扱いは未保存の候補に適用されます。保存済みコピーの照合に失敗した場合は異常停止し、未保存の候補が残る間は対象の手動解決も保留します。 [修正コミット](https://github.com/kenobix/Claude_practice/commit/e1d505ab7ab47fc68d70cc9fcb826ffe155bb433)・[候補保存の回帰試験](../../261128/file-sync/internal/local/recovery_reedit_test.go)

## 現行版の再現手順に残った旧SHA

ファイル同期ソフトの独立レビューで現行版の実演手順を対象HEADで実行したところ、スクリプトが製品ファイルの差分を検出して停止しました。現行版のコマンドに以前の `--product-sha` 指定が残っていたためです。その指定を外し、スクリプトの既定動作で現在のHEADと照合するように手順を直しました。最終承認HEADで掲載どおりに実行し、出力の `product_sha` がそのHEADと一致することを確認しました。実演の観測19項目は試行ごとに変わるIDとポートをそろえて動画の記録と照合しました。次回も最終確認の対象HEADで掲載コマンドを実行します。過去の計測の再現では、取得時の製品コードを明示する手順を使います。 [修正コミット](https://github.com/kenobix/Claude_practice/commit/63aecdad22d3ced70b296395bd390150d8c1e347)・[実演スクリプト](../../261128/file-sync/tools/verify_mvp.py)・[PR #13](https://github.com/kenobix/Claude_practice/pull/13)

## 指定した失敗に無関係なpanicが混ざる

System Verification Labの判定器は、変異版の診断が想定どおりかを確認します。対象テスト以外のpanicがパッケージイベントや標準エラーに混ざると、判定器が見逃す場合があります。最終レビューでは保存済みログに該当出力がないことを確かめ、利用者がこの制約を受け入れました。同種の試験では [判定器の負例と原ログの確認](formal-verification.md#モデルを実装の回帰に結びつける) を使います。 [PR #18の正式受入](https://github.com/kenobix/Claude_practice/pull/18)

## checkpointの確定途中で以前の世代が欠ける

MiniLM Labの独立レビューで、保存中に容量不足が起きると、置換途中で保持対象のcheckpointがそろわなくなることが分かりました。修正後は [世代ファイルとマニフェストの確定](testing-and-reliability.md#世代ファイルの確定と復旧) を使い、確定点の前後で参照できる世代と、再試行後の整理を確認しました。FIFOの相手を待つ時間も上限に収めるため、期限を起動側に移しました。 [保存・待機時間の再確認](../../261202/docs/l2_recheck.md#レビュー後の世代管理と待機時間)・[PR #17の正式受入](https://github.com/kenobix/Claude_practice/pull/17)
